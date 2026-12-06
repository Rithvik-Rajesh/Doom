#!/usr/bin/env python3
"""
BookMyShow watcher: alerts on Telegram when a specific cinema starts listing
a movie in a specific format.

Run once per invocation (cron calls it every 10 minutes).

  python bms_watch.py            # normal run (what cron does)
  python bms_watch.py --check    # print what BMS currently shows, send nothing
  python bms_watch.py --test     # send one test Telegram message
"""
import fcntl
import json
import os
import random
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from curl_cffi import requests

HERE = Path(__file__).resolve().parent
STATE_FILE = HERE / "state.json"
LOCK_FILE = HERE / ".lock"
IST = ZoneInfo("Asia/Kolkata")


# ---------------------------------------------------------------- config ---
def load_config():
    """Read KEY=VALUE lines from config.env (secrets live there, not in code)."""
    cfg = {}
    path = HERE / "config.env"
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    cfg.update({k: v for k, v in os.environ.items() if k.startswith(("TG_", "BMS_"))})
    return cfg


CFG = load_config()
TG_TOKEN = CFG.get("TG_BOT_TOKEN", "")
TG_CHAT = CFG.get("TG_CHAT_ID", "")
VENUE_CODE = CFG.get("BMS_VENUE_CODE", "FNCO")          # Cinepolis: Fun Republic Mall
VENUE_LABEL = CFG.get("BMS_VENUE_LABEL", "Cinepolis: Fun Republic Mall")
FORMAT_WORDS = [w.strip().lower() for w in CFG.get("BMS_FORMAT_WORDS", "infinity,3d").split(",") if w.strip()]
FORMAT_LABEL = CFG.get("BMS_FORMAT_LABEL", "Infinity Vision 3D")  # only used in messages
LANGUAGE = CFG.get("BMS_LANGUAGE", "english")
DATES = [d.strip() for d in CFG.get("BMS_DATES", "20261217").split(",") if d.strip()]
EVENT = CFG.get("BMS_EVENT", "ET00526306")
SLUG = CFG.get("BMS_SLUG", "avengers-doomsday")
CITY = CFG.get("BMS_CITY", "coimbatore")
SPAM_COUNT = int(CFG.get("SPAM_COUNT", "5"))            # messages per run once found
FAIL_ALERT_AFTER = int(CFG.get("FAIL_ALERT_AFTER", "6"))  # 6 runs = ~1 hour broken


def page_url(date):
    return (f"https://in.bookmyshow.com/movies/{CITY}/{SLUG}/buytickets/{EVENT}/{date}"
            f"?etCodes={EVENT}&language={LANGUAGE}&refEventCode={EVENT}")


# ----------------------------------------------------------------- state ---
def load_state():
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def save_state(st):
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1))
    tmp.replace(STATE_FILE)  # atomic: never leaves a half-written file


# -------------------------------------------------------------- telegram ---
def tg(method, **params):
    if not TG_TOKEN:
        raise RuntimeError("TG_BOT_TOKEN missing in config.env")
    r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/{method}", json=params, timeout=20)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram {method} failed: {data}")
    return data["result"]


def send(text):
    tg("sendMessage", chat_id=TG_CHAT, text=text, disable_web_page_preview=True)


def stop_requested(st):
    """Check whether you sent /stop (or /start to resume) to the bot.
    This is *outbound* polling, so it works without a public IP."""
    try:
        updates = tg("getUpdates", offset=st.get("tg_offset", 0), timeout=0)
    except Exception as e:
        log(f"getUpdates failed: {e}")
        return st.get("stopped", False)
    for u in updates:
        st["tg_offset"] = u["update_id"] + 1
        msg = u.get("message") or {}
        if str(msg.get("chat", {}).get("id")) != str(TG_CHAT):
            continue  # ignore strangers who find your bot
        text = (msg.get("text") or "").strip().lower()
        if text.startswith("/stop"):
            st["stopped"] = True
            send("🛑 Stopped alerts. Send /resume to start again.")
        elif text.startswith("/resume"):
            st["stopped"] = False
            send("▶️ Alerts resumed.")
        elif text.startswith("/status"):
            send(f"👀 Alive. Last result: {st.get('last_summary', 'n/a')}")
    return st.get("stopped", False)


# --------------------------------------------------------------- scraping ---
def fetch_state_json(date, attempts=3):
    """Download the page and extract the JSON blob BMS embeds in it.
    Cloudflare occasionally blocks a single request, so retry with backoff."""
    last = None
    for i in range(attempts):
        if i:
            time.sleep(15 * i + random.uniform(0, 10))
        try:
            # impersonate="chrome" makes the TLS handshake look like real Chrome.
            # Plain curl / python-requests get a Cloudflare 403 instead.
            r = requests.get(page_url(date), impersonate="chrome", timeout=40,
                             headers={"Accept-Language": "en-IN,en;q=0.9"})
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code} (Cloudflare block?)")
            m = re.search(r"__INITIAL_STATE__\s*=\s*", r.text)
            if not m:
                raise RuntimeError("no __INITIAL_STATE__ in page (layout changed or bot-check page)")
            state, _ = json.JSONDecoder().raw_decode(r.text, m.end())
            return state
        except Exception as e:
            last = e
    raise RuntimeError(f"{last} (after {attempts} tries)")


def walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)


def venue_cards(state):
    """Only look inside the showtimes data. The footer also mentions Cinepolis
    as a plain link, so a simple 'text in page' check would give false alarms."""
    api = state.get("showtimesFunctionalApi", {})
    seen, cards = set(), []
    for d in walk(api):
        if d.get("type") == "venue-card":
            code = (d.get("additionalData") or {}).get("venueCode")
            if code and code not in seen:
                seen.add(code)
                cards.append(d)
    return cards


def showtime_formats(card):
    """Return [(time, format_string)] for each showtime in a venue card."""
    out = []
    for sec in card.get("showtimesSections", []):
        for s in sec.get("showtimes", []):
            fmts = [d["format"] for d in walk(s)
                    if isinstance(d.get("format"), str) and ("•" in d["format"] or "|" in d["format"])]
            fmt = fmts[0] if fmts else json.dumps(s)  # fallback: search the whole blob
            out.append((s.get("title", "?"), fmt))
    return out


def matches(fmt):
    f = fmt.lower()
    return all(w in f for w in FORMAT_WORDS) and LANGUAGE in f


def check_date(date):
    cards = venue_cards(fetch_state_json(date))
    if not cards:
        raise RuntimeError("0 venues parsed (BMS changed layout?)")
    names = [f'{c["additionalData"].get("venueName", "?")} [{c["additionalData"].get("venueCode")}]'
             for c in cards]
    formats = {n: sorted({f[:90] for _, f in showtime_formats(c)}) for n, c in zip(names, cards)}
    target = next((c for c in cards if c["additionalData"].get("venueCode") == VENUE_CODE), None)
    if target is None:
        return {"listed": False, "hits": [], "all": [], "venues": names, "formats": formats}
    shows = showtime_formats(target)
    return {"listed": True, "hits": [s for s in shows if matches(s[1])], "all": shows,
            "venues": names, "formats": formats}


# ------------------------------------------------------------------- main ---
def log(msg):
    print(f"{datetime.now(IST):%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def run():
    st = load_state()
    stopped = stop_requested(st)
    results, errors = {}, []

    for date in DATES:
        try:
            results[date] = check_date(date)
        except Exception as e:
            errors.append(f"{date}: {e}")
        time.sleep(random.uniform(2, 5))  # be polite between dates

    # --- broken-checker alarm: silence must mean "not open", never "broken"
    if errors and not results:
        st["fails"] = st.get("fails", 0) + 1
        log(f"ERROR ({st['fails']} in a row): {errors}")
        if st["fails"] == FAIL_ALERT_AFTER:
            send(f"⚠️ BMS watcher failing for {st['fails']} runs:\n" + "\n".join(errors))
        save_state(st)
        return
    if st.get("fails", 0) >= FAIL_ALERT_AFTER:
        send("✅ BMS watcher recovered.")
    st["fails"] = 0

    hits = {d: r for d, r in results.items() if r["hits"]}
    listed = {d: r for d, r in results.items() if r["listed"] and not r["hits"]}

    if hits:
        summary = "FOUND " + ", ".join(hits)
        lines = [f"🚨🎬 {VENUE_LABEL} — {FORMAT_LABEL} is OPEN!"]
        for d, r in hits.items():
            lines.append(f"{d}: " + ", ".join(t for t, _ in r["hits"]))
            lines.append(page_url(d))
        lines.append("Reply /stop to silence.")
        if not stopped:
            for i in range(SPAM_COUNT):
                send(f"[{i + 1}/{SPAM_COUNT}] " + "\n".join(lines))
                time.sleep(1.2)  # Telegram allows ~1 msg/sec per chat
    elif listed:
        summary = f"venue listed, but no {FORMAT_LABEL} show"
        key = json.dumps({d: r["all"] for d, r in listed.items()}, sort_keys=True)
        if st.get("partial_key") != key and not stopped:  # notify once per change
            st["partial_key"] = key
            body = "\n".join(f"{d}: " + "; ".join(f"{t} [{f[:60]}]" for t, f in r["all"])
                             for d, r in listed.items())
            send(f"👀 {VENUE_LABEL} is now listed, but no {FORMAT_LABEL} show yet:\n{body}")
    else:
        summary = "not listed yet"

    st["last_summary"] = f"{summary} @ {datetime.now(IST):%d %b %H:%M}"
    if errors:
        st["last_summary"] += f" (errors: {errors})"
    log(st["last_summary"])

    # --- daily heartbeat at ~9 AM IST, so you trust the silence
    today = datetime.now(IST).strftime("%Y-%m-%d")
    if datetime.now(IST).hour >= 9 and st.get("heartbeat") != today:
        st["heartbeat"] = today
        venues = next(iter(results.values()))["venues"]
        send(f"💓 Daily check-in: watcher alive. Status: {summary}.\n"
             f"Venues currently listed: {', '.join(venues)}")
    save_state(st)


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--check":
        for date in DATES:
            r = check_date(date)
            print(f"\n{date}: venues showing it ({len(r['venues'])}):")
            for v in r["venues"]:
                print(f"   - {v}")
                for f in r["formats"][v]:
                    print(f"        format: {f}")
            print(f"  your venue {VENUE_CODE} listed: {r['listed']}")
            for t, f in r["all"]:
                print(f"   {t:>9}  {'MATCH ' if matches(f) else '      '}{f[:90]}")
        return
    if arg == "--test":
        send("✅ Test message from your BMS watcher. Notifications work!")
        print("sent")
        return

    # Lock so two runs never overlap (e.g. if one hangs on the network).
    with open(LOCK_FILE, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("previous run still going; skipping")
            return
        run()


if __name__ == "__main__":
    main()
