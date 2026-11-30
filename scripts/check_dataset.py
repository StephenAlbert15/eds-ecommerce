"""
check_dataset.py
Lokasi: eds_project/scripts/check_dataset.py
Memeriksa jumlah, relasi antar-berkas, dan cacat data yang sengaja disisipkan.
"""
import json
from pathlib import Path

import pandas as pd
import pdfplumber

SRC = Path(__file__).resolve().parent.parent / "data" / "source"

pes = pd.read_csv(SRC / "pesanan.csv")
ulas = pd.read_csv(SRC / "ulasan.csv")
tik = pd.DataFrame(json.load(open(SRC / "tiket_keluhan.json", encoding="utf-8")))
with pdfplumber.open(SRC / "kebijakan_penanganan_keluhan.pdf") as pdf:
    tbl = pdf.pages[0].extract_tables()[0]
sla = pd.DataFrame(tbl[1:], columns=tbl[0])

print("=== 1. JUMLAH DATA ===")
print("Baris pesanan.csv      :", len(pes), "| order_id unik:", pes.order_id.nunique())
print("Baris ulasan.csv       :", len(ulas), "| review_id unik:", ulas.review_id.nunique())
print("Record tiket (JSON)    :", len(tik), "| ticket_id unik:", tik.ticket_id.nunique())
print("Kategori SLA di PDF    :", len(sla))

pes_u = pes.drop_duplicates()
status = pes_u.status_pesanan.str.strip().str.lower()
print("\n=== 2. DISTRIBUSI STATUS (setelah dibersihkan & de-duplikasi) ===")
print(status.value_counts().to_string())

print("\n=== 3. RELASI ANTAR-BERKAS ===")
valid_orders = set(pes.order_id)
print("Ulasan dengan order_id tidak ada di pesanan:", (~ulas.order_id.isin(valid_orders)).sum())
print("Tiket  dengan order_id tidak ada di pesanan:", (~tik.order_id.isin(valid_orders)).sum())
kat_pdf = set(sla["Kategori Keluhan"].str.strip().str.lower())
kat_tik = tik.kategori_keluhan.str.strip().str.lower()
print("Tiket dengan kategori tidak ada di PDF     :", (~kat_tik.isin(kat_pdf)).sum())
print("Pesanan punya >1 ulasan:", (ulas.drop_duplicates().groupby("order_id").size() > 1).sum())
print("Pesanan punya >1 tiket :", (tik.drop_duplicates().groupby("order_id").size() > 1).sum())

print("\n=== 4. CACAT DATA YANG DISISIPKAN (target < 5% per berkas) ===")
kirim = pd.to_datetime(pes.tanggal_pengiriman)
terima = pd.to_datetime(pes.tanggal_diterima)
cacat_pes = {
    "baris duplikat": int(pes.duplicated().sum()),
    "diterima < dikirim": int((terima < kirim).sum()),
    "estimasi kosong (status diterima)": int((pes.status_pesanan.str.strip().str.lower().eq("diterima")
                                              & pes.estimasi_pengiriman.isna()).sum()),
    "total_pembayaran <= 0": int((pes.total_pembayaran <= 0).sum()),
    "status tidak seragam": int((pes.status_pesanan != pes.status_pesanan.str.strip().str.lower()).sum()),
}
cacat_ulas = {
    "baris duplikat": int(ulas.duplicated().sum()),
    "rating di luar 1-5": int((~ulas.rating.between(1, 5)).sum()),
    "komentar kosong": int(ulas.komentar.isna().sum()),
    "order_id tidak ada": int((~ulas.order_id.isin(valid_orders)).sum()),
}
dibuat = pd.to_datetime(tik.waktu_dibuat)
selesai = pd.to_datetime(tik.waktu_selesai)
cacat_tik = {
    "record duplikat": int(tik.duplicated().sum()),
    "selesai < dibuat": int((selesai < dibuat).sum()),
    "kategori tidak seragam": int((tik.kategori_keluhan != tik.kategori_keluhan.str.strip()).sum()),
}
for nama, cacat, total in [("pesanan", cacat_pes, len(pes)), ("ulasan", cacat_ulas, len(ulas)),
                           ("tiket", cacat_tik, len(tik))]:
    jml = sum(cacat.values())
    print(f"{nama}: {cacat} -> {jml}/{total} = {jml / total:.1%}")

print("\n=== 5. KETEPATAN PENGIRIMAN (pesanan diterima, bersih) ===")
d = pes_u[status == "diterima"].copy()
d = d[pd.to_datetime(d.tanggal_diterima) >= pd.to_datetime(d.tanggal_pengiriman)]
telat = pd.to_datetime(d.tanggal_diterima).dt.date > pd.to_datetime(d.estimasi_pengiriman).dt.date
print(f"Terlambat: {telat.mean():.1%} dari {len(d)} pesanan")
print("\nSelesai. Kalau angka di atas sesuai target, lanjut ke Tahap 5.")
