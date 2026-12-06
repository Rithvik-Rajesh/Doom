#!/usr/bin/env bash
# FALLBACK ONLY: use this if `crontab -e` is not allowed on the server.
# Start inside tmux (see SETUP.md). Unlike cron, it does NOT survive a reboot.
cd "$(dirname "$0")" || exit 1
while true; do
  ./venv/bin/python bms_watch.py >> watch.log 2>&1
  sleep 600
done
