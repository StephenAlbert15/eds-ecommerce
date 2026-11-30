"""
config.py
Lokasi: eds_project/src/config.py

Pengaturan bersama untuk skrip ETL: lokasi folder dan koneksi database.
ETL login sebagai eds_admin (password dibaca dari file .env).
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env", encoding="utf-8-sig")

DATA_DIR = ROOT_DIR / "data"
SOURCE_DIR = DATA_DIR / "source"
INCOMING_DIR = DATA_DIR / "incoming"
PROCESSED_DIR = DATA_DIR / "processed"
LOG_DIR = ROOT_DIR / "logs"


def database_url():
    password = os.getenv("EDS_ADMIN_PASSWORD")
    if not password:
        raise SystemExit("EDS_ADMIN_PASSWORD tidak ditemukan di file .env")
    return URL.create(
        "postgresql+psycopg2",
        username="eds_admin",
        password=password,
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.getenv("DB_NAME", "eds_db"),
    )
