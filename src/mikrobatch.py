"""
mikrobatch.py
Lokasi: eds_project/src/mikrobatch.py

Tahap 11: pemroses mikro-batch (dipicu Windows Task Scheduler tiap 5 menit).

Alur satu putaran:
  1. Cari berkas baru di data/incoming:
       pesanan_*.csv, ulasan_*.csv, tiket_*.json
  2. Baca berkas (Extract), lalu jalankan Transform + UPSERT (Load)
     memakai modul ETL yang sama dengan etl.py. Hasil dicatat di
     analytics.etl_run_log (mode 'mikrobatch').
  3. Sukses -> berkas dipindah ke data/processed.
     Gagal  -> berkas dipindah ke data/failed (tidak diulang terus-menerus).
  4. Semua kejadian ditulis ke logs/mikrobatch.log.

Jalankan manual:  python .\\src\\mikrobatch.py
"""
import logging
import os
import shutil
import sys
import time
from datetime import datetime

from sqlalchemy import create_engine

import config
from extract import baca_csv, baca_json
from load import (baca_staging, muat_analytics, muat_staging, mulai_log,
                  selesai_log, simpan_kualitas)
from transform import transformasi

FAILED_DIR = config.DATA_DIR / "failed"
LOCK_FILE = config.LOG_DIR / "mikrobatch.lock"
LOG_FILE = config.LOG_DIR / "mikrobatch.log"

# (jenis data, pola nama berkas)
POLA = [("pesanan", "pesanan_*.csv"),
        ("ulasan", "ulasan_*.csv"),
        ("tiket", "tiket_*.json")]
TUNGGU_DETIK = 3        # abaikan berkas yang baru saja diubah (mungkin masih disalin)
LOCK_KADALUARSA = 30 * 60

log = logging.getLogger("mikrobatch")


def siapkan_log():
    for folder in (config.INCOMING_DIR, config.PROCESSED_DIR, FAILED_DIR, config.LOG_DIR):
        folder.mkdir(parents=True, exist_ok=True)
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    for handler in (logging.FileHandler(LOG_FILE, encoding="utf-8"),
                    logging.StreamHandler(sys.stdout)):
        handler.setFormatter(fmt)
        log.addHandler(handler)


def ambil_kunci():
    """Cegah dua putaran berjalan bersamaan."""
    if LOCK_FILE.exists() and time.time() - LOCK_FILE.stat().st_mtime > LOCK_KADALUARSA:
        LOCK_FILE.unlink()
    try:
        fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
        return True
    except FileExistsError:
        return False


def cari_berkas():
    """Kembalikan (daftar (jenis, path), daftar berkas tak dikenal)."""
    sekarang = time.time()
    siap = [p for p in sorted(config.INCOMING_DIR.iterdir())
            if p.is_file() and sekarang - p.stat().st_mtime >= TUNGGU_DETIK]
    dikenal, nama_dikenal = [], set()
    for jenis, pola in POLA:
        for p in siap:
            if p.match(pola):
                dikenal.append((jenis, p))
                nama_dikenal.add(p.name)
    tak_dikenal = [p for p in siap if p.name not in nama_dikenal]
    return dikenal, tak_dikenal


def pindahkan(path, tujuan):
    target = tujuan / path.name
    if target.exists():  # hindari menimpa berkas lama
        target = tujuan / f"{datetime.now():%Y%m%d_%H%M%S}_{path.name}"
    shutil.move(str(path), str(target))
    return target


def baca_berkas(daftar):
    """Extract per berkas; berkas rusak dipisahkan, yang lain tetap diproses."""
    data = {"pesanan": [], "ulasan": [], "tiket": [], "sla": []}
    baik = []
    for jenis, path in daftar:
        try:
            baris = baca_json(path) if jenis == "tiket" else baca_csv(path, jenis)
        except Exception as error:
            log.error("Gagal membaca %s: %s", path.name, error)
            pindahkan(path, FAILED_DIR)
            continue
        data[jenis].extend(baris)
        baik.append(path)
        log.info("Dibaca %s (%s): %d baris", path.name, jenis, len(baris))
    return data, baik


def proses_batch(engine, data, baik):
    """Transform + UPSERT dalam satu transaksi; dicatat di etl_run_log."""
    with engine.begin() as conn:
        run_id = mulai_log(conn, "mikrobatch")
    berkas = [p.name for p in baik]
    log.info("ETL mikro-batch mulai (run_id=%d)", run_id)
    try:
        with engine.begin() as conn:
            muat_staging(conn, data)
            hasil = transformasi(baca_staging(conn))
            muat_analytics(conn, hasil)
            simpan_kualitas(conn, run_id, hasil)
            dibaca = sum(len(v) for v in data.values())
            dimuat = sum(1 for k in ("pesanan", "ulasan", "tiket")
                         for r in hasil[k] if r["source_file"] in berkas)
            ditolak = sum(1 for r in hasil["tolak"] if r["source_file"] in berkas)
            selesai_log(conn, run_id, "sukses", ", ".join(berkas),
                        dibaca, dimuat, ditolak)
    except Exception as error:
        with engine.begin() as conn:
            selesai_log(conn, run_id, "gagal", ", ".join(berkas), pesan=str(error)[:1000])
        raise
    log.info("ETL sukses (run_id=%d): dibaca=%d dimuat=%d ditolak=%d",
             run_id, dibaca, dimuat, ditolak)
    for r in hasil["tolak"]:
        if r["source_file"] in berkas:
            log.warning("Ditolak %s %s: %s", r["tabel"], r["kunci"], r["alasan"])


def main():
    siapkan_log()
    if not ambil_kunci():
        log.info("Putaran sebelumnya masih berjalan, dilewati.")
        return 0
    try:
        daftar, tak_dikenal = cari_berkas()
        for p in tak_dikenal:
            log.warning("Nama berkas tidak dikenali, dipindah ke failed: %s", p.name)
            pindahkan(p, FAILED_DIR)
        if not daftar:
            log.info("Tidak ada berkas baru di data/incoming.")
            return 0

        data, baik = baca_berkas(daftar)
        if not baik:
            return 1

        engine = create_engine(config.database_url())
        try:
            proses_batch(engine, data, baik)
        except Exception as error:
            log.error("ETL GAGAL: %s: %s", type(error).__name__, error)
            for p in baik:
                pindahkan(p, FAILED_DIR)
            return 1
        finally:
            engine.dispose()

        for p in baik:
            pindahkan(p, config.PROCESSED_DIR)
        log.info("%d berkas dipindah ke data/processed", len(baik))
        return 0
    finally:
        LOCK_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
