"""
Tahap 5 - Verifikasi database eds_db.

Lokasi simpan : <folder proyek>\\src\\check_db.py
Jalankan      : python .\\src\\check_db.py

Skrip ini hanya MEMBACA. Tidak ada data yang diubah.
"""
import sys
from pathlib import Path

import psycopg2

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

OBJEK_WAJIB = {
    ("staging", "stg_pesanan"),
    ("staging", "stg_ulasan"),
    ("staging", "stg_tiket"),
    ("staging", "stg_kebijakan_sla"),
    ("analytics", "dim_kebijakan_sla"),
    ("analytics", "pesanan"),
    ("analytics", "ulasan"),
    ("analytics", "tiket"),
    ("analytics", "frekuensi_kata"),
    ("analytics", "etl_run_log"),
    ("analytics", "dq_hasil"),
    ("analytics", "dq_reject"),
    ("analytics", "v_metadata_kebaruan"),
}


def baca_env(path):
    """Baca file .env sederhana (KUNCI=nilai). utf-8-sig membuang BOM bila ada."""
    if not path.exists():
        sys.exit(f"[GAGAL] File .env tidak ditemukan: {path}")
    hasil = {}
    for baris in path.read_text(encoding="utf-8-sig").splitlines():
        baris = baris.strip()
        if not baris or baris.startswith("#") or "=" not in baris:
            continue
        kunci, nilai = baris.split("=", 1)
        nilai = nilai.strip()
        if len(nilai) >= 2 and nilai[0] == nilai[-1] and nilai[0] in "\"'":
            nilai = nilai[1:-1]
        hasil[kunci.strip()] = nilai
    return hasil


def sambung(env, user, kunci_password):
    if kunci_password not in env:
        sys.exit(f"[GAGAL] {kunci_password} tidak ada di file .env")
    conn = psycopg2.connect(
        host=env.get("DB_HOST", "localhost"),
        port=env.get("DB_PORT", "5432"),
        dbname=env.get("DB_NAME", "eds_db"),
        user=user,
        password=env[kunci_password],
    )
    conn.autocommit = True
    return conn


def cek_objek(env):
    print("=== 1. Daftar tabel dan view (login: eds_admin) ===")
    conn = sambung(env, "eds_admin", "EDS_ADMIN_PASSWORD")
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT table_schema, table_name, table_type
            FROM information_schema.tables
            WHERE table_schema IN ('staging', 'analytics')
            ORDER BY table_schema, table_name
            """
        )
        baris = cur.fetchall()
    conn.close()

    for skema, nama, jenis in baris:
        label = "view" if jenis == "VIEW" else "tabel"
        print(f"  {skema}.{nama} ({label})")

    ada = {(skema, nama) for skema, nama, _ in baris}
    kurang = sorted(OBJEK_WAJIB - ada)
    if kurang:
        for skema, nama in kurang:
            print(f"  [GAGAL] belum ada: {skema}.{nama}")
        return False
    print(f"  [OK] {len(OBJEK_WAJIB)} objek wajib lengkap")
    return True


def cek_hak_akses(env, user, kunci_password):
    print(f"\n=== Hak akses: {user} ===")
    conn = sambung(env, user, kunci_password)
    lulus = True
    with conn.cursor() as cur:
        # Harus BISA membaca schema analytics
        try:
            cur.execute("SELECT COUNT(*) FROM analytics.pesanan")
            print(f"  [OK] bisa membaca analytics.pesanan ({cur.fetchone()[0]} baris)")
        except psycopg2.Error as e:
            print(f"  [GAGAL] tidak bisa membaca analytics.pesanan: {e}")
            lulus = False

        # Harus DITOLAK membaca schema staging
        try:
            cur.execute("SELECT COUNT(*) FROM staging.stg_pesanan")
            print("  [GAGAL] staging.stg_pesanan terbaca, seharusnya ditolak")
            lulus = False
        except psycopg2.Error as e:
            if e.pgcode == "42501":  # insufficient_privilege
                print("  [OK] akses ke staging ditolak")
            else:
                print(f"  [GAGAL] error lain saat cek staging: {e}")
                lulus = False

        # Tidak boleh menulis ke analytics
        try:
            cur.execute(
                """
                SELECT has_table_privilege('analytics.pesanan', 'INSERT')
                    OR has_table_privilege('analytics.pesanan', 'UPDATE')
                    OR has_table_privilege('analytics.pesanan', 'DELETE')
                """
            )
            if cur.fetchone()[0]:
                print("  [GAGAL] role ini punya hak tulis, seharusnya hanya baca")
                lulus = False
            else:
                print("  [OK] tidak punya hak tulis")
        except psycopg2.Error as e:
            print(f"  [GAGAL] tidak bisa memeriksa hak tulis: {e}")
            lulus = False
    conn.close()
    return lulus


def main():
    env = baca_env(ENV_PATH)
    try:
        hasil = [cek_objek(env)]
        if hasil[0]:
            hasil.append(cek_hak_akses(env, "eds_analyst", "EDS_ANALYST_PASSWORD"))
            hasil.append(cek_hak_akses(env, "metabase_ro", "METABASE_RO_PASSWORD"))
    except psycopg2.OperationalError as e:
        sys.exit(f"[GAGAL] Tidak bisa terhubung ke database: {e}")

    if all(hasil):
        print("\nHASIL: TAHAP 5 LULUS")
    else:
        print("\nHASIL: TAHAP 5 BELUM LULUS (lihat baris [GAGAL])")
        sys.exit(1)


if __name__ == "__main__":
    main()
