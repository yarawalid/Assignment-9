"""Central configuration, secrets loading and logging setup."""
import logging
import os
import re
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
RAW_FILE = DATA_DIR / "raw_weather_data.json"
TRANSFORMED_FILE = DATA_DIR / "transformed_weather_data.csv"
REJECTED_FILE = DATA_DIR / "rejected_records.csv"
LOG_FILE = LOG_DIR / "etl.log"

API_URL = "https://api.openweathermap.org/data/2.5/weather"
REQUEST_TIMEOUT = 10          # seconds, every API call
MAX_RETRIES = 3               # after the initial request (4 attempts total)
RETRY_DELAYS = [2, 4, 8]      # seconds before retry 1, 2, 3
MAX_RETRY_AFTER = 60          # cap for the Retry-After header (seconds)

CITIES = [
    {"name": "Alexandria", "lat": 31.2001, "lon": 29.9187},
    {"name": "Cairo",      "lat": 30.0444, "lon": 31.2357},
    {"name": "Giza",       "lat": 30.0131, "lon": 31.2089},
    {"name": "Tanta",      "lat": 30.7865, "lon": 31.0004},
    {"name": "Mansoura",   "lat": 31.0409, "lon": 31.3785},
]


def get_api_key() -> str:
    key = os.getenv("OPENWEATHER_API_KEY")
    if not key:
        raise RuntimeError("OPENWEATHER_API_KEY is not set (see .env.example)")
    return key


def get_connection_string() -> str:
    driver = os.getenv("DB_DRIVER", "ODBC Driver 17 for SQL Server")
    server = os.getenv("DB_SERVER", "localhost")
    database = os.getenv("DB_NAME", "WeatherDB")
    parts = [f"DRIVER={{{driver}}}", f"SERVER={server}", f"DATABASE={database}"]
    if os.getenv("DB_TRUSTED_CONNECTION", "yes").lower() == "yes":
        parts.append("Trusted_Connection=yes")
    else:
        parts += [f"UID={os.getenv('DB_USER', '')}", f"PWD={os.getenv('DB_PASSWORD', '')}"]
    parts.append("TrustServerCertificate=yes")
    return ";".join(parts) + ";"


def redact(text) -> str:
    """Remove secrets (API key, DB password) from any text before logging."""
    text = str(text)
    text = re.sub(r"appid=[^&\s'\"]+", "appid=***", text, flags=re.I)
    text = re.sub(r"PWD=[^;]+", "PWD=***", text, flags=re.I)
    return text


def setup_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if root.handlers:
        return
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    for handler in (logging.FileHandler(LOG_FILE, encoding="utf-8"), logging.StreamHandler()):
        handler.setFormatter(fmt)
        root.addHandler(handler)
