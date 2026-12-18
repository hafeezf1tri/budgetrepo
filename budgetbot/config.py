import os
from datetime import datetime
from zoneinfo import ZoneInfo

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
DATA_DIR = os.environ.get("DATA_DIR", "./data")
TIMEZONE = ZoneInfo(os.environ.get("TZ", "Asia/Kuala_Lumpur"))
CURRENCY = os.environ.get("CURRENCY", "RM")
# Optional: lock the bot to one Telegram chat id. If empty, the first person
# to send /start becomes the owner and everyone else is ignored.
OWNER_CHAT_ID = os.environ.get("OWNER_CHAT_ID", "").strip()
# Optional password for the web dashboard (username is ignored).
WEB_PASSWORD = os.environ.get("WEB_PASSWORD", "")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")


def now():
    return datetime.now(TIMEZONE)


def money(amount: float) -> str:
    return f"{CURRENCY}{amount:,.2f}"
