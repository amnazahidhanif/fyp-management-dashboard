"""Settings read from backend/.env, falling back to database/.env (same DB login)."""
import os
import secrets

from dotenv import load_dotenv

_HERE = os.path.dirname(os.path.abspath(__file__))
_BACKEND = os.path.dirname(_HERE)
load_dotenv(os.path.join(_BACKEND, ".env"))
load_dotenv(os.path.join(_BACKEND, "..", "database", ".env"))   # does not override values already set

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "fyp_db")
DB_SSL = os.getenv("DB_SSL", "").lower() in ("1", "true", "yes")
DB_SSL_CA = os.getenv("DB_SSL_CA", "")

JWT_SECRET = os.getenv("JWT_SECRET") or secrets.token_hex(32)
JWT_SECRET_IS_RANDOM = not os.getenv("JWT_SECRET")
JWT_ALGORITHM = "HS256"
JWT_HOURS = int(os.getenv("JWT_HOURS", "8"))

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
INVITE_DAYS = 7

MIN_CREDITS = 100              # earned credit hours needed to be eligible for FYP
MIN_GROUP, MAX_GROUP = 2, 4
UPLOAD_DIR = os.path.join(_BACKEND, "uploads")
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
# Due dates are stored without a time zone. They are compared with the current time at this offset from UTC (Pakistan = 5).
LOCAL_UTC_OFFSET_HOURS = float(os.getenv("LOCAL_UTC_OFFSET_HOURS", "5"))

SIMILARITY_FLAG = 75.0          # proposals at or above this are flagged
TURNITIN_LIMIT = 17.0           # documents above this fail
LOCK_YEARS = 3
