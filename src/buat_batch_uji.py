"""
buat_batch_uji.py
Lokasi: eds_project/src/buat_batch_uji.py

Membuat satu paket berkas incremental contoh di data/incoming untuk menguji
mikro-batch. Isi paket:
  - 3 pesanan baru (diproses, dikirim, diterima)
  - 1 pesanan lama berstatus 'dikirim' yang kini 'diterima' (uji UPSERT/pembaruan)
  - 2 ulasan baru, 1 tiket baru
Nomor ID dilanjutkan dari nomor terbesar di staging, jadi aman dijalankan berulang.
Jalankan:  python .\\src\\buat_batch_uji.py
"""
import json
import re
from datetime import datetime, timedelta

import pandas as pd
from sqlalchemy import create_engine, text

import config

FMT = "%Y-%m-%d %H:%M:%S"


def nomor_berikut(conn, tabel, kolom, awalan):
    ada = conn.execute(text(f"SELECT {kolom} FROM {tabel}")).scalars().all()
    angka = [int(m.group(1)) for v in ada
             if v and (m := re.fullmatch(rf"{awalan}-(\d{{4}})", v.strip())) and v.strip() != "ORD-9999"]
    return max(angka, default=0) + 1


def main():
    engine = create_engine(config.database_url())
    with engine.begin() as conn:
        o = nomor_berikut(conn, "staging.stg_pesanan", "order_id", "ORD")
        r = nomor_berikut(conn, "staging.stg_ulasan", "review_id", "REV")
        t = nomor_berikut(conn, "staging.stg_tiket", "ticket_id", "TKT")
        lama = conn.execute(text("""
            SELECT order_id, customer_id, tanggal_pesanan, total_pembayaran,
                   tanggal_pengiriman, estimasi_pengiriman
            FROM analytics.pesanan WHERE status_pesanan = 'dikirim'
            ORDER BY order_id LIMIT 1""")).mappings().first()
    engine.dispose()

    sekarang = datetime.now().replace(microsecond=0)
    f = lambda d: d.strftime(FMT)
    id_baru = [f"ORD-{o + i:04d}" for i in range(3)]

    pesanan = [
        {"order_id": id_baru[0], "customer_id": "CUST-001", "tanggal_pesanan": f(sekarang),
         "status_pesanan": "diproses", "total_pembayaran": 125000,
         "tanggal_pengiriman": None, "tanggal_diterima": None,
         "estimasi_pengiriman": (sekarang + timedelta(days=4)).strftime("%Y-%m-%d")},
        {"order_id": id_baru[1], "customer_id": "CUST-002",
         "tanggal_pesanan": f(sekarang - timedelta(days=1)),
         "status_pesanan": "dikirim", "total_pembayaran": 240000,
         "tanggal_pengiriman": f(sekarang), "tanggal_diterima": None,
         "estimasi_pengiriman": (sekarang + timedelta(days=3)).strftime("%Y-%m-%d")},
        {"order_id": id_baru[2], "customer_id": "CUST-003",
         "tanggal_pesanan": f(sekarang - timedelta(days=5)),
         "status_pesanan": "diterima", "total_pembayaran": 310000,
         "tanggal_pengiriman": f(sekarang - timedelta(days=4)),
         "tanggal_diterima": f(sekarang - timedelta(days=1)),
         "estimasi_pengiriman": (sekarang - timedelta(days=2)).strftime("%Y-%m-%d")},
    ]
    id_lama = None
    if lama:
        id_lama = lama["order_id"]
        kirim = lama["tanggal_pengiriman"]
        pesanan.append({
            "order_id": id_lama, "customer_id": lama["customer_id"],
            "tanggal_pesanan": f(lama["tanggal_pesanan"]), "status_pesanan": "diterima",
            "total_pembayaran": int(lama["total_pembayaran"]),
            "tanggal_pengiriman": f(kirim), "tanggal_diterima": f(kirim + timedelta(days=2)),
            "estimasi_pengiriman": lama["estimasi_pengiriman"].strftime("%Y-%m-%d")})

    ulasan = [
        {"review_id": f"REV-{r:04d}", "order_id": id_baru[2], "rating": 2,
         "judul_ulasan": "Pengiriman lambat",
         "komentar": "Barang sampai terlambat dan kemasan kurang rapi.",
         "tanggal_ulasan": f(sekarang)},
    ]
    if id_lama:
        ulasan.append({
            "review_id": f"REV-{r + 1:04d}", "order_id": id_lama, "rating": 5,
            "judul_ulasan": "Mantap",
            "komentar": "Barang sesuai pesanan dan sampai dengan aman.",
            "tanggal_ulasan": f(sekarang)})

    tiket = [{
        "ticket_id": f"TKT-{t:04d}", "order_id": id_baru[2],
        "kategori_keluhan": "Keterlambatan Pengiriman", "status_tiket": "baru",
        "waktu_dibuat": f(sekarang), "waktu_respons": None, "waktu_selesai": None}]

    stempel = sekarang.strftime("%Y%m%d_%H%M%S")
    config.INCOMING_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(pesanan).to_csv(config.INCOMING_DIR / f"pesanan_{stempel}.csv",
                                 index=False, encoding="utf-8")
    pd.DataFrame(ulasan).to_csv(config.INCOMING_DIR / f"ulasan_{stempel}.csv",
                                index=False, encoding="utf-8")
    with open(config.INCOMING_DIR / f"tiket_{stempel}.json", "w", encoding="utf-8") as fh:
        json.dump(tiket, fh, ensure_ascii=False, indent=2)

    print(f"Paket uji dibuat di {config.INCOMING_DIR}  (stempel {stempel})")
    print(f"  pesanan: {len(pesanan)} baris (pembaruan pesanan lama: {id_lama})")
    print(f"  ulasan : {len(ulasan)} baris")
    print(f"  tiket  : {len(tiket)} baris")


if __name__ == "__main__":
    main()
