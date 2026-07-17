# Photo-to-PDF Telegram Bot

A minimal bot that collects photos you send and merges them into one PDF, in the order sent.

## 1. Create the bot on Telegram

1. Open Telegram, search for **@BotFather**.
2. Send `/newbot`, follow the prompts (pick a name, then a username ending in `bot`).
3. BotFather will give you a token that looks like `123456789:AAxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`.

## 2. Set up the project

```bash
python3 -m venv venv
source venv/bin/activate      # on Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## 3. Add your token

Open `bot.py` and replace:

```python
BOT_TOKEN = "PUT_YOUR_BOT_TOKEN_HERE"
```

with your real token.

## 4. Run it

```bash
python bot.py
```

Leave this running (in a terminal, tmux session, or as a background service) — that's what keeps the bot online.

## 5. Use it

- Open your bot in Telegram, send `/start`.
- Send photos one by one (as photos, not "files" — though files work too).
- Send `/done` — the bot replies with a single PDF containing every photo, in the order you sent them.
- Send `/clear` any time to wipe the current batch and start fresh.

## Notes / things you may want to change later

- **Storage is in-memory only.** If the bot process restarts, anything not yet turned into a PDF is lost. Fine for personal use; if you want persistence across restarts, images would need to be saved to disk or a database instead of a Python dict.
- **Runs via polling**, so it needs to stay running somewhere (your own machine, a small VPS, or a free-tier host like Railway/Render). If you want it always-on without leaving your laptop open, deploying to a small cloud server is the simplest route.
- Currently one shared list per chat — since this is for your own single-user use, that's not an issue, but if others use the same bot, each Telegram chat_id is already isolated automatically, so it actually works fine multi-user too.
