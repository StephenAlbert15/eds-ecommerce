"""
etl.py
Lokasi: eds_project/src/etl.py

Program utama ETL (pemuatan awal dari data/source).
Jalankan dari folder proyek:  python .\\src\\etl.py
Aman dijalankan berulang (UPSERT, tidak menggandakan data).
"""
import sys

from sqlalchemy import create_engine, text

import config
from extract import ekstrak_semua
from load import (baca_staging, muat_analytics, muat_staging, mulai_log,
                  selesai_log, simpan_kualitas)
from transform import transformasi


def jalankan(engine, folder, mode):
    with engine.begin() as conn:
        run_id = mulai_log(conn, mode)
    print(f"ETL mulai (run_id={run_id}, mode={mode})")

    try:
        data, berkas = ekstrak_semua(folder)
        print("[1/3] Extract : " + ", ".join(f"{k}={len(v)}" for k, v in data.items()))

        # Satu transaksi: bila ada yang gagal, semua perubahan dibatalkan
        with engine.begin() as conn:
            muat_staging(conn, data)
            hasil = transformasi(baca_staging(conn))
            print("[2/3] Transform selesai")
            muat_analytics(conn, hasil)
            simpan_kualitas(conn, run_id, hasil)

            dibaca = sum(len(v) for v in data.values())
            dimuat = sum(1 for k in ("sla", "pesanan", "ulasan", "tiket")
                         for r in hasil[k] if r["source_file"] in berkas)
            ditolak = sum(1 for r in hasil["tolak"] if r["source_file"] in berkas)
            selesai_log(conn, run_id, "sukses", ", ".join(berkas),
                        dibaca, dimuat, ditolak)
    except Exception as error:
        with engine.begin() as conn:
            selesai_log(conn, run_id, "gagal", pesan=str(error)[:1000])
        raise

    print("[3/3] Load selesai")
    cetak_ringkasan(engine, hasil, dibaca, dimuat, ditolak)


def cetak_ringkasan(engine, hasil, dibaca, dimuat, ditolak):
    print(f"\nBaris dibaca={dibaca}  dimuat={dimuat}  ditolak={ditolak}")

    print("\nIsi schema analytics:")
    with engine.begin() as conn:
        for tabel in ("dim_kebijakan_sla", "pesanan", "ulasan", "tiket",
                      "frekuensi_kata"):
            n = conn.execute(text(f"SELECT count(*) FROM analytics.{tabel}")).scalar_one()
            print(f"  {tabel:<18}: {n}")

    print("\nBaris ditolak:")
    for r in hasil["tolak"]:
        print(f"  {r['tabel']:<8} {str(r['kunci']):<9} {r['alasan']}")

    print("\nAturan kualitas data yang menemukan masalah:")
    for r in hasil["dq"]:
        if r["jumlah_gagal"]:
            print(f"  {r['tabel']:<8} {r['dimensi']:<12} {r['aturan']}: "
                  f"{r['jumlah_gagal']}/{r['jumlah_diperiksa']}")
    print("\nHASIL: ETL SUKSES")


def main():
    engine = create_engine(config.database_url())
    try:
        jalankan(engine, config.SOURCE_DIR, mode="awal")
    except Exception as error:
        print(f"\nHASIL: ETL GAGAL -> {type(error).__name__}: {error}")
        sys.exit(1)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
