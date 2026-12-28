"""Settings, read once from the environment (or a .env file)."""
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

LLM_MODEL = os.getenv("LLM_MODEL", "offline")
LLM_REQUESTS_PER_MINUTE = float(os.getenv("LLM_REQUESTS_PER_MINUTE", "12"))
POSTGRES_DSN = os.getenv("POSTGRES_DSN", "postgresql://repair:repair@127.0.0.1:5440/repair")
MONGO_URI = os.getenv("MONGO_URI", "mongodb://127.0.0.1:27018")
MONGO_DB = os.getenv("MONGO_DB", "repair")

# Conversation limits: after these the case goes to a human instead of looping.
MAX_DIALS = 2
MAX_MENU_TRIES = 3
MAX_ASKS_PER_FIELD = 2
MAX_QUESTIONS = 3
MODEL_TIMEOUT_SECONDS = 15   # a customer is waiting on the line


def tomorrow() -> date:
    """Tomorrow in India, where the customers are."""
    return (datetime.now(ZoneInfo("Asia/Kolkata")) + timedelta(days=1)).date()
