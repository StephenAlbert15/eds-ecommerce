"""
jalankan_query.py
Lokasi: eds_project/src/jalankan_query.py

Tahap 8: menjalankan semua query di sql/02_analitik.sql dan menampilkan hasilnya.
Login sebagai eds_analyst (hanya boleh membaca schema analytics).
Hasil juga disimpan ke logs/hasil_analitik.txt

    python .\\src\\jalankan_query.py
"""
import os
import re
import sys

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

import config  # sekaligus memuat file .env

BERKAS_SQL = config.ROOT_DIR / "sql" / "02_analitik.sql"
BERKAS_HASIL = config.LOG_DIR / "hasil_analitik.txt"


def baca_query(path):
    """Pecah berkas SQL menjadi daftar (kode, judul, query)."""
    isi = path.read_text(encoding="utf-8-sig")
    daftar = []
    for bagian in re.split(r"^-- name ", isi, flags=re.MULTILINE)[1:]:
        judul, _, badan = bagian.partition("\n")
        query = badan.split(";")[0]
        query = "\n".join(
            b for b in query.splitlines() if not b.lstrip().startswith("--"))
        kode, _, nama = judul.strip().partition(" ")
        daftar.append((kode, nama, query.strip()))
    return daftar


def main():
    password = os.getenv("EDS_ANALYST_PASSWORD")
    if not password:
        sys.exit("EDS_ANALYST_PASSWORD tidak ditemukan di file .env")
    engine = create_engine(URL.create(
        "postgresql+psycopg2", username="eds_analyst", password=password,
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.getenv("DB_NAME", "eds_db")))

    keluaran, gagal = [], 0
    daftar = baca_query(BERKAS_SQL)
    for kode, nama, query in daftar:
        keluaran.append(f"\n=== {kode}. {nama} ===")
        try:
            # satu transaksi per query agar error tidak menjalar
            with engine.begin() as conn:
                baris = [dict(r) for r in conn.execute(text(query)).mappings().all()]
            keluaran.append(pd.DataFrame(baris).to_string(index=False)
                            if baris else "(tidak ada data)")
        except Exception as error:
            gagal += 1
            keluaran.append(f"[GAGAL] {error}")
    engine.dispose()

    keluaran.append(f"\nHASIL: {len(daftar) - gagal} dari {len(daftar)} query berhasil")
    laporan = "\n".join(keluaran)
    print(laporan)
    BERKAS_HASIL.parent.mkdir(exist_ok=True)
    BERKAS_HASIL.write_text(laporan, encoding="utf-8")
    print(f"Tersimpan di {BERKAS_HASIL}")
    if gagal:
        sys.exit(1)


if __name__ == "__main__":
    main()
