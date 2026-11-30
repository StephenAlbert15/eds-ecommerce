"""
uji_sistem.py
Lokasi: eds_project/src/uji_sistem.py

Tahap 12a: pengujian sistem (Tabel 5.1, tahap 4).
  U1 Idempotensi ETL       : etl.py dijalankan ulang, jumlah baris tidak berubah
  U2 Skenario mikro-batch  : paket baru masuk, jumlah bertambah sesuai, jalan ulang tidak menggandakan
  U3 Kualitas data         : ringkasan 4 dimensi dari run 'awal' terakhir
  U4 Hak akses (RBAC)      : metabase_ro hanya boleh membaca analytics
Hasil ditulis ke logs/hasil_pengujian.txt.
Hentikan tugas terjadwal dulu agar tidak berebut berkas:  .\scripts\hapus_task.ps1
"""
import os
import subprocess
import sys
import time
from datetime import datetime

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

import config

PY = sys.executable
TABEL = ["staging.stg_pesanan", "staging.stg_ulasan", "staging.stg_tiket",
         "staging.stg_kebijakan_sla", "analytics.dim_kebijakan_sla",
         "analytics.pesanan", "analytics.ulasan", "analytics.tiket"]
baris_laporan, gagal = [], []


def tulis(teks=""):
    print(teks)
    baris_laporan.append(teks)


def periksa(nama, lulus, rincian=""):
    tulis(f"  [{'LULUS' if lulus else 'GAGAL'}] {nama} {rincian}".rstrip())
    if not lulus:
        gagal.append(nama)


def hitung(engine):
    with engine.begin() as c:
        return {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar_one() for t in TABEL}


def jalankan(*argumen):
    return subprocess.run([PY, *argumen], cwd=config.ROOT_DIR, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def u1_idempotensi(engine):
    tulis("\nU1. Idempotensi ETL (etl.py dijalankan 2 kali)")
    sebelum = hitung(engine)
    for i in (1, 2):
        h = jalankan("src/etl.py")
        periksa(f"etl.py putaran {i} sukses", h.returncode == 0 and "ETL SUKSES" in h.stdout)
    sesudah = hitung(engine)
    for t in TABEL:
        periksa(f"{t} tetap", sebelum[t] == sesudah[t], f"({sebelum[t]} -> {sesudah[t]})")


def u2_mikrobatch(engine):
    tulis("\nU2. Skenario mikro-batch")
    sebelum = hitung(engine)
    h = jalankan("src/buat_batch_uji.py")
    periksa("paket uji dibuat", h.returncode == 0)
    time.sleep(4)
    h = jalankan("src/mikrobatch.py")
    periksa("mikrobatch.py sukses", h.returncode == 0 and "ETL sukses" in h.stdout)
    sesudah = hitung(engine)
    for t, tambah in (("analytics.pesanan", 3), ("analytics.ulasan", 2), ("analytics.tiket", 1)):
        periksa(f"{t} bertambah {tambah}", sesudah[t] - sebelum[t] == tambah,
                f"({sebelum[t]} -> {sesudah[t]})")
    periksa("folder incoming kosong", not any(config.INCOMING_DIR.iterdir()))
    h = jalankan("src/mikrobatch.py")
    periksa("putaran kedua tanpa berkas baru", "Tidak ada berkas baru" in h.stdout)
    akhir = hitung(engine)
    periksa("jumlah baris tidak berubah", akhir == sesudah)
    with engine.begin() as c:
        mode, status = c.execute(text(
            "SELECT mode, status FROM analytics.etl_run_log ORDER BY run_id DESC LIMIT 1")).one()
    periksa("log terakhir tercatat mikrobatch/sukses", (mode, status) == ("mikrobatch", "sukses"),
            f"({mode}/{status})")


def u3_kualitas(engine):
    tulis("\nU3. Kualitas data (run 'awal' terakhir)")
    with engine.begin() as c:
        run = c.execute(text(
            "SELECT max(run_id) FROM analytics.etl_run_log WHERE mode='awal' AND status='sukses'")).scalar_one()
        tulis(f"  run_id = {run}")
        tulis(f"  {'dimensi':<13}{'diperiksa':>10}{'gagal':>8}{'lolos %':>10}")
        for d, p, g in c.execute(text("""
            SELECT dimensi, sum(jumlah_diperiksa), sum(jumlah_gagal) FROM analytics.dq_hasil
            WHERE run_id = :r GROUP BY dimensi ORDER BY dimensi"""), {"r": run}):
            persen = 100 * (1 - g / p) if p else 100
            tulis(f"  {d:<13}{p:>10}{g:>8}{persen:>10.1f}")
        tulis("  Baris ditolak per tabel:")
        for t, n in c.execute(text("""
            SELECT tabel, count(*) FROM analytics.dq_reject WHERE run_id = :r
            GROUP BY tabel ORDER BY tabel"""), {"r": run}):
            tulis(f"    {t:<8}{n}")


def u4_akses():
    tulis("\nU4. Hak akses (RBAC): login sebagai metabase_ro")
    sandi = os.getenv("METABASE_RO_PASSWORD")
    if not sandi:
        periksa("METABASE_RO_PASSWORD ada di .env", False)
        return
    ro = create_engine(URL.create(
        "postgresql+psycopg2", username="metabase_ro", password=sandi,
        host=os.getenv("DB_HOST", "localhost"), port=int(os.getenv("DB_PORT", "5432")),
        database=os.getenv("DB_NAME", "eds_db")))
    uji = [("boleh membaca analytics.pesanan", "SELECT count(*) FROM analytics.pesanan", True),
           ("dilarang membaca staging.stg_pesanan", "SELECT count(*) FROM staging.stg_pesanan", False),
           ("dilarang menulis analytics.pesanan",
            "DELETE FROM analytics.pesanan WHERE order_id = 'TIDAK-ADA'", False)]
    for nama, sql, boleh in uji:
        try:
            with ro.begin() as c:
                c.execute(text(sql))
            berhasil = True
        except Exception:
            berhasil = False
        periksa(nama, berhasil == boleh)
    ro.dispose()


def main():
    engine = create_engine(config.database_url())
    tulis(f"HASIL PENGUJIAN SISTEM EDS  -  {datetime.now():%Y-%m-%d %H:%M:%S}")
    try:
        u1_idempotensi(engine)
        u2_mikrobatch(engine)
        u3_kualitas(engine)
        u4_akses()
    finally:
        engine.dispose()
    tulis("\n" + ("SEMUA PENGUJIAN LULUS" if not gagal else f"ADA YANG GAGAL: {', '.join(gagal)}"))
    config.LOG_DIR.mkdir(exist_ok=True)
    (config.LOG_DIR / "hasil_pengujian.txt").write_text("\n".join(baris_laporan), encoding="utf-8")
    sys.exit(1 if gagal else 0)


if __name__ == "__main__":
    main()
