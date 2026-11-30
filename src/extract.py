"""
extract.py
Lokasi: eds_project/src/extract.py

Tahap EXTRACT: membaca 4 sumber data apa adanya (semua nilai berupa teks).
"""
import json

import pandas as pd
import pdfplumber

KOLOM = {
    "pesanan": [
        "order_id", "customer_id", "tanggal_pesanan", "status_pesanan",
        "total_pembayaran", "tanggal_pengiriman", "tanggal_diterima",
        "estimasi_pengiriman",
    ],
    "ulasan": [
        "review_id", "order_id", "rating", "judul_ulasan", "komentar",
        "tanggal_ulasan",
    ],
    "tiket": [
        "ticket_id", "order_id", "kategori_keluhan", "status_tiket",
        "waktu_dibuat", "waktu_respons", "waktu_selesai",
    ],
    "sla": [
        "kategori_keluhan", "prioritas", "batas_respons_jam",
        "batas_penyelesaian_jam",
    ],
}


def _beri_nomor(baris, nama_berkas):
    """Tambahkan asal berkas dan nomor baris (mulai dari 1)."""
    return [
        {"source_file": nama_berkas, "row_num": nomor, **isi}
        for nomor, isi in enumerate(baris, start=1)
    ]


def _cek_kolom(ada, jenis, nama_berkas):
    kurang = [k for k in KOLOM[jenis] if k not in ada]
    if kurang:
        raise ValueError(f"{nama_berkas}: kolom tidak ditemukan: {', '.join(kurang)}")


def baca_csv(path, jenis):
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    _cek_kolom(df.columns, jenis, path.name)
    return _beri_nomor(df[KOLOM[jenis]].to_dict("records"), path.name)


def baca_json(path):
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError(f"{path.name}: isi JSON harus berupa daftar (list) tiket")
    semua_kunci = {k for item in data for k in item}
    _cek_kolom(semua_kunci, "tiket", path.name)
    baris = [
        {k: None if item.get(k) is None else str(item[k]) for k in KOLOM["tiket"]}
        for item in data
    ]
    return _beri_nomor(baris, path.name)


def baca_pdf_sla(path):
    """Ambil tabel SLA dari PDF kebijakan menggunakan pdfplumber."""
    baris = []
    with pdfplumber.open(path) as pdf:
        for halaman in pdf.pages:
            for tabel in halaman.extract_tables():
                judul = " ".join(str(s) for s in tabel[0]).lower()
                if "kategori" not in judul or "prioritas" not in judul:
                    continue
                for isi in tabel[1:]:
                    sel = [" ".join(str(s or "").split()) for s in isi]
                    baris.append(dict(zip(KOLOM["sla"], sel)))
    if not baris:
        raise ValueError(f"{path.name}: tabel SLA tidak ditemukan")
    return _beri_nomor(baris, path.name)


def ekstrak_semua(folder):
    berkas = {
        "pesanan": folder / "pesanan.csv",
        "ulasan": folder / "ulasan.csv",
        "tiket": folder / "tiket_keluhan.json",
        "sla": folder / "kebijakan_penanganan_keluhan.pdf",
    }
    hilang = [str(p) for p in berkas.values() if not p.exists()]
    if hilang:
        raise FileNotFoundError("Berkas tidak ditemukan: " + ", ".join(hilang))
    data = {
        "pesanan": baca_csv(berkas["pesanan"], "pesanan"),
        "ulasan": baca_csv(berkas["ulasan"], "ulasan"),
        "tiket": baca_json(berkas["tiket"]),
        "sla": baca_pdf_sla(berkas["sla"]),
    }
    return data, [p.name for p in berkas.values()]
