# 🎬 DoomsDay: the BookMyShow Stalker

> *"I am inevitable."* — Thanos
> *"So is my Telegram spam."* — this repo

You want **one specific seat**, at **one specific theatre**, in **one specific format**, on **one specific date**. BookMyShow wants you to hit refresh 400 times a day until your thumb files for divorce.

This repo refreshes for you. It's a small Python script that checks BookMyShow every 10 minutes. The moment your theatre opens bookings in your format, it **spams your phone on Telegram** until you reply `/stop`. It's basically a very loyal, very annoying friend who never sleeps.

Built for: *Avengers: Doomsday*, English, **3D Infinity Vision**, at **Cinepolis: Fun Republic Mall, Coimbatore**.
Works for: any movie, any city, any theatre, any format, any date on BookMyShow India.

---

## 🤔 What it actually does

```
every 10 min:
   open the BookMyShow showtimes page for your movie + date
   is YOUR theatre listed?             no  -> stay quiet, judge you silently
   does it have YOUR format?           no  -> one polite "👀 it's listed, but not your format"
                                       yes -> 🚨🚨🚨🚨🚨 (x5, every 10 min, until /stop)
```

Bonus features, for the anxious:
- 💓 **Daily heartbeat** at about 9 AM IST, so silence means "not open yet", not "the script died on Tuesday".
- ⚠️ **"I'm broken" alert** if it fails for about an hour straight, plus a "✅ recovered" message when it comes back.
- 🛑 **Telegram commands**: `/stop`, `/resume`, `/status`. Messages from strangers who find your bot are ignored.
- 🕵️ **No false alarms from the footer.** BookMyShow lists every cinema in the page footer, so searching the page for "Cinepolis" lies. This script reads only the actual showtimes data.
- 🥷 **Gets past Cloudflare.** Plain `curl` and `requests` get a 403. This uses [`curl_cffi`](https://github.com/lexiforest/curl_cffi) to look like real Chrome.

---

## 🚀 Quick start (5 minutes, ¾ of which is Telegram)

**1. Make a Telegram bot.**
In Telegram, message **@BotFather**, send `/newbot`, and copy the **token**. Then send your new bot any message ("hi" is fine; bots are not picky). Open `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser and copy the number after `"chat":{"id":`. That's your **chat ID**.

**2. Install.**
```bash
git clone <this-repo> && cd <this-repo>
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
cp config.env.example config.env && chmod 600 config.env
```
Put your token and chat ID in `config.env`.

**3. Poke it.**
```bash
./venv/bin/python bms_watch.py --test     # sends a test message to your phone
./venv/bin/python bms_watch.py --check    # shows what BookMyShow lists right now, sends nothing
```

**4. Unleash it** (`crontab -e`, add one line, and use your real folder path):
```
*/10 * * * * cd $HOME/path/to/repo && ./venv/bin/python bms_watch.py >> watch.log 2>&1
```
Done. Go touch grass. It'll call you.

New to servers, SSH, cron and all that? **[SETUP.md](SETUP.md)** is the hand-holding version, with explanations.

---

## 🎯 Watch ANY movie, theatre, format and date

Everything lives in `config.env`. No code changes needed.

### Step 1: Get the movie details from the BookMyShow URL
On BookMyShow, open your movie, click **Book tickets**, and pick the language and a date. Your URL will look like this:

```
https://in.bookmyshow.com/movies/coimbatore/avengers-doomsday/buytickets/ET00526306/20261217?...&language=english...
                                 ^^^^^^^^^^ ^^^^^^^^^^^^^^^^^            ^^^^^^^^^^ ^^^^^^^^           ^^^^^^^
                                 BMS_CITY   BMS_SLUG                     BMS_EVENT  BMS_DATES          BMS_LANGUAGE
```

```ini
BMS_CITY=chennai
BMS_SLUG=some-other-movie
BMS_EVENT=ET00123456
BMS_LANGUAGE=tamil
BMS_DATES=20261218,20261219        # several dates: alerts if ANY of them matches
```

### Step 2: Find your theatre's code
```bash
./venv/bin/python bms_watch.py --check
```
```
20261217: venues showing it (2):
   - PVR: Brookefields Mall, Coimbatore [PBMC]
        format: English • MS-Infinity Vsn 3d | PXL
   - KG Cinemas: Coimbatore [KGCM]
        format: English • MS-Infinity Vsn 3d | DOLBY ATMOS
  your venue FNCO listed: False
```
The bit in `[brackets]` is the venue code. **But what if your theatre isn't listed yet?** (That's kind of the whole point.) Search for the theatre on BookMyShow and open its cinema page. The code is the last part of the URL:
`https://in.bookmyshow.com/cinemas/coimbatore/cinepolis-fun-republic-mall-coimbatore/`**`FNCO`**

```ini
BMS_VENUE_CODE=FNCO
BMS_VENUE_LABEL=Cinepolis: Fun Republic Mall    # just a pretty name for messages
```

### Step 3: Pick your format
Every show has a format label like `English • MS-Infinity Vsn 3d | DOLBY ATMOS`. Set `BMS_FORMAT_WORDS` to comma-separated words that must **all** appear in it (case doesn't matter). Copy them from the `format:` lines in `--check`.

| You want | Set `BMS_FORMAT_WORDS` to |
|---|---|
| Infinity Vision 3D (the default) | `infinity,3d` |
| IMAX 3D | `imax,3d` |
| Any IMAX | `imax` |
| Dolby Atmos | `dolby` |
| 4DX | `4dx` |
| Just tell me when it opens, any format | *(leave it empty)* `BMS_FORMAT_WORDS=` |

```ini
BMS_FORMAT_LABEL=IMAX 3D           # just a pretty name for messages
```

> ⚠️ The language check uses `BMS_LANGUAGE` too: the label must contain "english" (or whatever you set). A Tamil 3D show won't wake you up for an English booking.

### Step 4: Tune the chaos
```ini
SPAM_COUNT=5           # messages per run once found. 1 = civilised, 20 = unhinged
FAIL_ALERT_AFTER=6     # failed runs in a row before it complains (6 runs = about 1 hour)
```

---

## 📁 What's in the box

| File | What it is |
|---|---|
| `bms_watch.py` | The stalker itself. One file, one dependency |
| `config.env.example` | Template for your secrets and settings. Copy it to `config.env` |
| `requirements.txt` | Just `curl_cffi`, pinned |
| `run_loop.sh` | Plan B for when cron is forbidden: an infinite loop to run inside tmux |
| `SETUP.md` | Gentle server tutorial, plus a "how would a real company do this" section |
| `state.json`, `watch.log` | Created at runtime. Its memory and its diary |

**Don't commit `config.env`.** Your bot token gives full control of your bot.

---

## 🧯 Troubleshooting

| Symptom | Probably |
|---|---|
| `HTTP 403 (Cloudflare block?)` once in a while | Normal. It retries 3 times, then tries again next run |
| `HTTP 403` every single time | Your network's IP is blocked. Run it from a different machine or network |
| `0 venues parsed` | BookMyShow changed its page layout. Time to open an issue, or a beer |
| No messages at all, ever | `--test` failed, or the cron line has the wrong path. Check `watch.log` |
| Spam won't stop | Send `/stop` to the bot. If all else fails, `crontab -e` and delete the line |

---

## ⚖️ Be nice

- One check per 10 minutes is about as much traffic as a mildly obsessed human, and that's the intent. Please don't set it to every 10 seconds.
- Scraping may go against BookMyShow's terms of service. This is a personal-use toy, not a ticket-bot business. **It only notifies you. It doesn't book anything**, and it never will.
- When you've got your tickets, remove the cron line, delete the bot, and go enjoy the movie. 🍿

*Made because refreshing a page every 10 minutes is a job for a computer, not a person with exams.*
