# DoomsDay BMS Watcher: setup guide

Every 10 minutes your server opens the BookMyShow page for 17 Dec. If **Cinepolis: Fun Republic Mall** has an **English, Infinity Vision 3D** show, your phone gets Telegram messages every 10 minutes until you reply `/stop`.

```
 [your server] --cron every 10 min--> bms_watch.py --HTTPS--> bookmyshow.com
                                              |
                                              +--HTTPS--> api.telegram.org --> 📱 your phone
```

Every connection goes **out** from the server. Nothing comes in. That's why it works without a public IP (explained in section 3).

---

## 1. What you'll get on Telegram

| Message | When |
|---|---|
| 🚨 `[1/5] ... Infinity Vision 3D is OPEN!` ×5 | Every 10 min once it's live, until you send `/stop` |
| 👀 `Cinepolis is now listed, but no Infinity 3D show yet` | Once, if Cinepolis opens with other formats only |
| 💓 `Daily check-in: watcher alive` | Once a day, around 9 AM IST |
| ⚠️ `watcher failing for 6 runs` | If it's been broken for about an hour (blocked, site changed, etc.) |

Commands you can send the bot: `/stop`, `/resume`, `/status`.

**Why the heartbeat and failure alerts matter:** without them, getting no messages could mean "not open yet" or "the script died 3 days ago". With them, no messages always means "not open yet".

---

## 2. Step-by-step setup

### Step A: Create the Telegram bot (5 min, on your phone)
1. In Telegram, open **@BotFather** and send `/newbot`. Pick any name and username.
2. BotFather replies with a **token** like `7123456789:AAH...`. Treat it like a password.
3. Open your new bot and send it any message, e.g. `hi`. (A bot can't message you until you message it first.)
4. On your laptop, open this URL in a browser with your token pasted in:
   `https://api.telegram.org/bot<TOKEN>/getUpdates`
   Look for `"chat":{"id":123456789`. That number is your **chat ID**.

### Step B: Connect to the server
1. Turn on the VPN, if your server needs one.
2. `ssh yourusername@server-address` (whatever you've been given).

Optional but nice: add this to `~/.ssh/config` on your **Mac**, and from then on you just type `ssh myserver`:
```
Host myserver
    HostName server-address
    User yourusername
    IdentityFile ~/.ssh/id_ed25519
```

### Step C: Check the server can run it (on the server)
```bash
python3 --version
```
You need **3.9 or newer**.
```bash
uname -m
```
`x86_64` or `aarch64` are both fine.
```bash
crontab -l
```
"no crontab for you" is fine. "not allowed" means use the fallback in Step G.

### Step D: Copy the files (on your Mac, from this folder)
```bash
ssh myserver 'mkdir -p ~/doomsday'
```
```bash
scp bms_watch.py requirements.txt config.env.example run_loop.sh myserver:~/doomsday/
```

### Step E: Install (on the server)
```bash
cd ~/doomsday
```
```bash
python3 -m venv venv
```
```bash
./venv/bin/pip install -r requirements.txt
```
If `pip` hangs or times out, your network probably uses an HTTP proxy. Ask the admin for the address and run `export https_proxy=http://proxy:port` first. If `python3 -m venv` fails with "ensurepip not available", ask the admin to install `python3-venv`.

### Step F: Configure and test (on the server)
```bash
cp config.env.example config.env
```
```bash
nano config.env
```
Paste in your token and chat ID, then save with Ctrl+O, Enter, Ctrl+X.
```bash
chmod 600 config.env
```
`chmod 600` means only your user can read the file. Other students on a shared server can't see your token.

```bash
./venv/bin/python bms_watch.py --test
```
You should get a Telegram message. Then:
```bash
./venv/bin/python bms_watch.py --check
```
You should see something like:
```
20261217: venues -> ['PVR: Brookefields Mall, Coimbatore', 'KG Cinemas: Coimbatore']
  FNCO listed: False
```
**If `--check` shows `HTTP 403`** from the server (it works from home), Cloudflare is blocking the server's IP range. Run it 2–3 more times. If it never works, see "Plan B" in section 4.

### Step G: Schedule it every 10 minutes
```bash
crontab -e
```
(If it asks which editor to use, choose `nano`.) Add this one line at the bottom, then save:
```
*/10 * * * * cd $HOME/doomsday && ./venv/bin/python bms_watch.py >> watch.log 2>&1
```
After 10–20 minutes, check that it's running:
```bash
tail ~/doomsday/watch.log
```
Each run adds one line, like `2026-12-06 16:30:55 not listed yet @ 06 Dec 16:30`.

**Now you can log out and turn off the VPN.** Cron runs on the server itself, so your laptop doesn't need to stay connected.

**Fallback, only if cron isn't allowed:**
```bash
tmux new -s watch
```
```bash
~/doomsday/run_loop.sh
```
Then press Ctrl+B, then D, to detach (it keeps running). Later, `tmux attach -t watch` brings it back. This one stops if the server reboots, and the daily heartbeat is how you'd notice.

### Step H: Cleanup after you've booked 🍿
Run `crontab -e` and delete the line, then:
```bash
rm -rf ~/doomsday
```
Also delete the bot in @BotFather (`/deletebot`). Leave the server the way you found it.

---

## 3. Concepts, explained

**SSH.** An encrypted remote terminal. Your **key** is a cryptographic ID that proves who you are without sending a password. The **password** is the fallback. Never share either.

**VPN.** Some servers only accept SSH from inside their own network. The VPN makes your laptop look like it's inside, so it's only needed for *you* to reach the server. The server's own internet access has nothing to do with your VPN.

**"No public IP".** Many machines share one public address through a router (this is called *NAT*), like a hostel with one gate. People **inside can go out** freely (HTTPS to BookMyShow and Telegram), but **nobody outside can knock on your room** directly. So:
- ✅ Works: the script *calls out* to BMS and Telegram.
- ❌ Wouldn't work: anything that needs the outside world to *call in*, like Telegram **webhooks** or hosting a website.
- That's why `/stop` uses **polling** (`getUpdates`: the script asks Telegram "any new messages?") instead of a webhook (Telegram pushing to your server).

**Cron.** The OS's built-in scheduler. In `*/10 * * * *` the five fields are minute, hour, day, month and weekday. `*/10` means "every 10th minute". Gotchas I've already handled:
- Cron starts in your home folder with a bare `PATH`. That's why the line does `cd` first and uses the full `./venv/bin/python`.
- Its output would go nowhere (or to local mail), so `>> watch.log 2>&1` saves both normal output and errors to the log.
- The script also takes a lock file, so if a run ever hangs, the next one skips instead of piling up.

**venv.** A private folder of Python packages just for this project. You don't need admin rights, it doesn't touch the server's system Python, and `rm -rf` removes it cleanly.

**Secrets in `config.env`, not in code.** You can share or paste the code freely without leaking your token. `chmod 600` protects the file on a shared machine.

---

## 4. Decisions I made, and the traps they avoid

1. **A plain download gets blocked.** `curl` and Python `requests` both get **HTTP 403 from Cloudflare**, BookMyShow's bot shield. Cloudflare checks the *TLS fingerprint*: how your client says hello during the HTTPS handshake. Python's hello doesn't look like Chrome's. **`curl_cffi` with `impersonate="chrome"`** sends a Chrome-identical handshake, and that gets through (12/12 in testing).
2. **Searching the page for "Cinepolis" gives a false alarm today.** The page footer has a "Cinemas in Coimbatore" link list that already includes Cinepolis. So the script reads the actual **showtimes data** (the `__INITIAL_STATE__` JSON embedded in the page) and looks for venue code **`FNCO`**.
3. **Format matching.** On BMS, "3D Infinity Vision" shows up as `English • MS-Infinity Vsn 3d | DOLBY ATMOS`. A show counts as a match if its label contains `infinity`, `3d` and `english`. If Cinepolis opens with some *other* format first, you get one 👀 message so you're not left guessing.
4. **One-off blocks** are retried 3 times inside a run. You're only warned after about an hour of consecutive failures, so random blips don't spam you.
5. **Telegram over Discord.** A Discord webhook is slightly quicker to create (just paste a URL). But Telegram's phone notifications are more reliable, and two-way `/stop` is easy without a public IP. Other options: **ntfy.sh** (no account, just an app and a topic name, but anyone who guesses the topic can read it), email over SMTP (slow, ends up in spam), or SMS via Twilio (costs money).

**Plan B, if the server's IP is blocked:** run the exact same setup on your laptop with cron, or try a free always-on VM (Oracle Cloud's free tier). Either takes 5 minutes, because the script doesn't care where it runs.

---

## 5. "If this were a real production app": what you'd use instead

| Concern | This hack | Production answer |
|---|---|---|
| Scheduling | `cron` on one box | **systemd timers** (logs plus auto-restart), Kubernetes CronJobs, or serverless schedulers (AWS EventBridge plus Lambda, GitHub Actions `schedule`, Cloudflare Workers Cron) |
| Getting the data | Scraping HTML with browser impersonation | An **official partner API** with a contract. Scraping breaks whenever the site changes, and may violate its terms of service. Heavy scrapers use headless browsers (Playwright) plus proxy rotation, which is an arms race |
| State | `state.json` file | A database (SQLite, Postgres, or Redis for dedup/locks) |
| Notifications | Direct Telegram calls | A queue (SQS, RabbitMQ) with retries, plus a notification service (FCM/APNs push, Twilio, SES) |
| Inbound commands | Polling `getUpdates` | **Webhooks**, which need a public HTTPS endpoint (or a tunnel like Cloudflare Tunnel or ngrok when you have no public IP) |
| Secrets | `chmod 600` file | Secret managers (Vault, AWS Secrets Manager, Doppler) |
| "Is it alive?" | Daily heartbeat message | **Dead-man's-switch monitoring** (Healthchecks.io, Cronitor) plus metrics and alerting (Prometheus, Grafana, PagerDuty) |
| Deploying | `scp` | Git, CI/CD, Docker images |
| Many users or cinemas | Edit `config.env` | Users subscribe to (cinema, format, date) through a UI, and a worker fans out checks and dedups alerts |

The core idea scales unchanged: **poll, compare to the last known state, notify on change, and alert loudly when the poller itself breaks.**
