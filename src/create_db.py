"""
create_db.py
Lokasi: eds_project/src/create_db.py

Langkah 1 setup database (aman dijalankan berulang):
  1. Membuat role: eds_admin (full), eds_analyst (baca analytics), metabase_ro (read-only)
  2. Membuat database eds_db
  3. Menjalankan sql/01_schema.sql (schema staging & analytics + semua tabel)
  4. Mengatur hak akses (RBAC)
Butuh file .env (lihat panduan).
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

HOST = os.getenv("DB_HOST", "localhost")
PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "eds_db")
SUPER_USER = os.getenv("PG_SUPERUSER", "postgres")
SUPER_PASS = os.environ["PG_SUPERUSER_PASSWORD"]
ROLES = {
    "eds_admin": os.environ["EDS_ADMIN_PASSWORD"],
    "eds_analyst": os.environ["EDS_ANALYST_PASSWORD"],
    "metabase_ro": os.environ["METABASE_RO_PASSWORD"],
}


def url(user, password, db):
    return URL.create("postgresql+psycopg2", username=user, password=password,
                      host=HOST, port=int(PORT), database=db)


def sql_literal(value):
    return "'" + value.replace("'", "''") + "'"


def main():
    # --- 1 & 2: role dan database (di database 'postgres')
    admin = create_engine(url(SUPER_USER, SUPER_PASS, "postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        for role, pwd in ROLES.items():
            exists = c.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role}).scalar()
            if exists:
                c.execute(text(f"ALTER ROLE {role} LOGIN PASSWORD {sql_literal(pwd)}"))
                print(f"[role]  {role}: sudah ada (password diperbarui)")
            else:
                c.execute(text(f"CREATE ROLE {role} LOGIN PASSWORD {sql_literal(pwd)}"))
                print(f"[role]  {role}: dibuat")
        exists = c.execute(text("SELECT 1 FROM pg_database WHERE datname = :d"), {"d": DB_NAME}).scalar()
        if exists:
            print(f"[db]    {DB_NAME}: sudah ada")
        else:
            c.execute(text(f"CREATE DATABASE {DB_NAME} OWNER eds_admin"))
            print(f"[db]    {DB_NAME}: dibuat")
    admin.dispose()

    # --- 3: schema & tabel (dijalankan sebagai eds_admin)
    eng = create_engine(url("eds_admin", ROLES["eds_admin"], DB_NAME))
    ddl = (BASE_DIR / "sql" / "01_schema.sql").read_text(encoding="utf-8-sig")
    with eng.begin() as c:
        c.exec_driver_sql(ddl)
    print("[skema] staging & analytics beserta tabel: OK")

    # --- 4: hak akses (RBAC)
    grants = f"""
    REVOKE ALL ON SCHEMA staging FROM PUBLIC;
    REVOKE ALL ON SCHEMA analytics FROM PUBLIC;
    GRANT CONNECT ON DATABASE {DB_NAME} TO eds_analyst, metabase_ro;
    GRANT USAGE ON SCHEMA analytics TO eds_analyst, metabase_ro;
    GRANT SELECT ON ALL TABLES IN SCHEMA analytics TO eds_analyst, metabase_ro;
    ALTER DEFAULT PRIVILEGES FOR ROLE eds_admin IN SCHEMA analytics
        GRANT SELECT ON TABLES TO eds_analyst, metabase_ro;
    """
    with eng.begin() as c:
        c.exec_driver_sql(grants)
    print("[akses] eds_admin=full | eds_analyst & metabase_ro=baca schema analytics saja")
    eng.dispose()
    print("\nSelesai. Database siap dipakai untuk ETL.")


if __name__ == "__main__":
    main()

