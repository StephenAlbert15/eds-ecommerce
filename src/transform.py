"""
transform.py
Lokasi: eds_project/src/transform.py

Tahap TRANSFORM: uji kualitas data (kelengkapan, konsistensi, keunikan,
validitas), pembersihan, penolakan baris tidak valid, dan kolom turunan.
Input  : baris mentah dari schema staging (urut stg_id).
Output : data siap dimuat ke schema analytics.
"""
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation

import pandas as pd

from nlp import bersihkan_komentar, frekuensi_kata

STATUS_PESANAN = {"diproses", "dikirim", "diterima", "dibatalkan"}
STATUS_TIKET = {"baru", "diproses", "selesai"}

# Aturan nilai kosong per status pesanan (Tabel 4.4 proposal)
WAJIB_TERISI = {
    "diproses": ["estimasi_pengiriman"],
    "dikirim": ["tanggal_pengiriman", "estimasi_pengiriman"],
    "diterima": ["tanggal_pengiriman", "tanggal_diterima", "estimasi_pengiriman"],
    "dibatalkan": [],
}
HARUS_KOSONG = {
    "diproses": ["tanggal_pengiriman", "tanggal_diterima"],
    "dikirim": ["tanggal_diterima"],
    "diterima": [],
    "dibatalkan": ["tanggal_diterima"],  # tgl pengiriman & estimasi boleh kosong
}


# ---------------------------------------------------------------- bantuan
def teks(nilai):
    return "" if nilai is None else str(nilai).strip()


def baca_waktu(nilai, format_="%Y-%m-%d %H:%M:%S"):
    """Hasil: (datetime atau None, apakah formatnya benar)."""
    isi = teks(nilai)
    if not isi:
        return None, True
    try:
        return datetime.strptime(isi, format_), True
    except ValueError:
        return None, False


def kategori_penilaian(rating):
    if rating >= 4:
        return "positif"
    return "netral" if rating == 3 else "negatif"


def selisih_jam(awal, akhir):
    if awal is None or akhir is None:
        return None
    return (akhir - awal).total_seconds() / 3600


def bulat(angka):
    return None if angka is None else round(angka, 2)


class Pencatat:
    """Menampung hasil uji kualitas data dan baris yang ditolak."""

    def __init__(self):
        self.hitung = defaultdict(lambda: [0, 0])  # [diperiksa, gagal]
        self.tolak = []

    def cek(self, tabel, dimensi, aturan, gagal):
        angka = self.hitung[(tabel, dimensi, aturan)]
        angka[0] += 1
        angka[1] += int(bool(gagal))
        return bool(gagal)

    def tolak_baris(self, tabel, kunci, alasan, mentah):
        data = {k: v for k, v in mentah.items() if k not in ("stg_id", "loaded_at")}
        self.tolak.append({
            "tabel": tabel, "kunci": kunci or None, "alasan": alasan,
            "data_mentah": data, "source_file": mentah["source_file"],
        })

    def ringkasan_dq(self):
        return [
            {
                "tabel": tabel, "dimensi": dimensi, "aturan": aturan,
                "jumlah_diperiksa": periksa, "jumlah_gagal": gagal,
                "persen_lolos": round(100 * (periksa - gagal) / periksa, 2),
            }
            for (tabel, dimensi, aturan), (periksa, gagal) in self.hitung.items()
        ]


def saring(tabel, baris, kolom_kunci, validasi, catat):
    """
    Jalankan validasi pada semua baris.
    - Duplikat kunci di dalam satu berkas: hanya kemunculan pertama dipakai.
    - Kunci sama di berkas berbeda: berkas yang lebih baru menang (pembaruan).
    """
    terlihat, bersih = set(), {}
    for r in baris:
        kunci = teks(r[kolom_kunci])
        tanda = (r["source_file"], kunci)
        duplikat = catat.cek(
            tabel, "keunikan", f"{kolom_kunci} tidak duplikat dalam satu berkas",
            kunci != "" and tanda in terlihat)
        kosong = catat.cek(
            tabel, "kelengkapan", f"{kolom_kunci} terisi", kunci == "")
        data, alasan = validasi(r, catat)
        if kosong:
            alasan.insert(0, f"{kolom_kunci} kosong")
        if duplikat:
            catat.tolak_baris(tabel, kunci, f"duplikat {kolom_kunci}", r)
            continue
        terlihat.add(tanda)
        if alasan:
            catat.tolak_baris(tabel, kunci, "; ".join(alasan), r)
            continue
        data[kolom_kunci] = kunci
        data["source_file"] = r["source_file"]
        bersih[kunci] = data
    return bersih


# ---------------------------------------------------------------- validasi
def validasi_pesanan(r, catat):
    t, alasan = "pesanan", []
    asli = r["status_pesanan"] or ""
    status = teks(asli).lower()

    catat.cek(t, "kelengkapan", "customer_id terisi", not teks(r["customer_id"]))
    catat.cek(t, "kelengkapan", "tanggal_pesanan terisi", not teks(r["tanggal_pesanan"]))
    catat.cek(t, "konsistensi", "penulisan status_pesanan seragam", asli != status)
    if catat.cek(t, "validitas", "status_pesanan termasuk daftar status",
                 status not in STATUS_PESANAN):
        alasan.append("status_pesanan tidak dikenal")

    total = None
    isi_total = teks(r["total_pembayaran"])
    if not catat.cek(t, "kelengkapan", "total_pembayaran terisi", not isi_total):
        try:
            total = Decimal(isi_total)
        except InvalidOperation:
            total = None
        if catat.cek(t, "validitas", "total_pembayaran berupa angka > 0",
                     total is None or not total.is_finite() or total <= 0):
            alasan.append("total_pembayaran tidak valid")

    nilai = {}
    for kolom in ("tanggal_pesanan", "tanggal_pengiriman", "tanggal_diterima",
                  "estimasi_pengiriman"):
        fmt = "%Y-%m-%d" if kolom == "estimasi_pengiriman" else "%Y-%m-%d %H:%M:%S"
        nilai[kolom], benar = baca_waktu(r[kolom], fmt)
        if teks(r[kolom]) and catat.cek(t, "validitas", f"format {kolom} benar", not benar):
            alasan.append(f"format {kolom} salah")

    for kolom in WAJIB_TERISI.get(status, []):
        catat.cek(t, "kelengkapan", f"{kolom} terisi (status {status})",
                  not teks(r[kolom]))
    for kolom in HARUS_KOSONG.get(status, []):
        catat.cek(t, "kelengkapan", f"{kolom} kosong (status {status})",
                  bool(teks(r[kolom])))

    pesan = nilai["tanggal_pesanan"]
    kirim = nilai["tanggal_pengiriman"]
    terima = nilai["tanggal_diterima"]
    if pesan and kirim and catat.cek(
            t, "konsistensi", "tanggal_pengiriman >= tanggal_pesanan", kirim < pesan):
        alasan.append("tanggal_pengiriman sebelum tanggal_pesanan")
    if kirim and terima and catat.cek(
            t, "konsistensi", "tanggal_diterima >= tanggal_pengiriman", terima < kirim):
        alasan.append("tanggal_diterima sebelum tanggal_pengiriman")

    estimasi = nilai["estimasi_pengiriman"]
    data = {
        "customer_id": teks(r["customer_id"]) or None,
        "tanggal_pesanan": pesan,
        "status_pesanan": status,
        "total_pembayaran": total,
        "tanggal_pengiriman": kirim,
        "tanggal_diterima": terima,
        "estimasi_pengiriman": estimasi.date() if estimasi else None,
    }
    return data, alasan


def cek_relasi(tabel, order_id, semua_order, order_valid, catat):
    """Aturan relasi order_id ke pesanan. Hasil: daftar alasan penolakan."""
    if catat.cek(tabel, "kelengkapan", "order_id terisi", not order_id):
        return ["order_id kosong"]
    if catat.cek(tabel, "konsistensi", "order_id ada di data pesanan",
                 order_id not in semua_order):
        return ["order_id tidak ada di data pesanan"]
    if order_id not in order_valid:
        return ["pesanan induk ditolak"]
    return []


def buat_validasi_ulasan(semua_order, order_valid):
    def validasi(r, catat):
        t = "ulasan"
        order_id = teks(r["order_id"])
        alasan = cek_relasi(t, order_id, semua_order, order_valid, catat)

        rating = None
        isi = teks(r["rating"])
        if catat.cek(t, "kelengkapan", "rating terisi", not isi):
            alasan.append("rating kosong")
        else:
            if isi.isdecimal():
                rating = int(isi)
            if catat.cek(t, "validitas", "rating antara 1 sampai 5",
                         rating is None or not 1 <= rating <= 5):
                alasan.append("rating di luar 1-5")
                rating = None

        komentar = teks(r["komentar"])
        catat.cek(t, "kelengkapan", "komentar terisi", not komentar)
        catat.cek(t, "kelengkapan", "tanggal_ulasan terisi", not teks(r["tanggal_ulasan"]))
        tanggal, benar = baca_waktu(r["tanggal_ulasan"])
        if teks(r["tanggal_ulasan"]) and catat.cek(
                t, "validitas", "format tanggal_ulasan benar", not benar):
            alasan.append("format tanggal_ulasan salah")

        data = {
            "order_id": order_id,
            "rating": rating,
            "kategori_penilaian": kategori_penilaian(rating) if rating else None,
            "judul_ulasan": teks(r["judul_ulasan"]) or None,
            "komentar": komentar or None,
            "komentar_bersih": bersihkan_komentar(komentar) or None,
            "tanggal_ulasan": tanggal,
        }
        return data, alasan
    return validasi


def buat_validasi_tiket(semua_order, order_valid, sla):
    nama_baku = {k.lower(): k for k in sla}

    def validasi(r, catat):
        t = "tiket"
        order_id = teks(r["order_id"])
        alasan = cek_relasi(t, order_id, semua_order, order_valid, catat)

        asli = r["kategori_keluhan"] or ""
        kategori = nama_baku.get(" ".join(asli.split()).lower())
        catat.cek(t, "konsistensi", "penulisan kategori_keluhan seragam",
                  kategori is not None and asli != kategori)
        if catat.cek(t, "validitas", "kategori_keluhan ada di kebijakan",
                     kategori is None):
            alasan.append("kategori_keluhan tidak ada di kebijakan")

        asli_status = r["status_tiket"] or ""
        status = teks(asli_status).lower()
        catat.cek(t, "konsistensi", "penulisan status_tiket seragam", asli_status != status)
        if catat.cek(t, "validitas", "status_tiket termasuk daftar status",
                     status not in STATUS_TIKET):
            alasan.append("status_tiket tidak dikenal")

        nilai = {}
        for kolom in ("waktu_dibuat", "waktu_respons", "waktu_selesai"):
            nilai[kolom], benar = baca_waktu(r[kolom])
            if teks(r[kolom]) and catat.cek(
                    t, "validitas", f"format {kolom} benar", not benar):
                alasan.append(f"format {kolom} salah")
        dibuat = nilai["waktu_dibuat"]
        respons = nilai["waktu_respons"]
        selesai = nilai["waktu_selesai"]

        if catat.cek(t, "kelengkapan", "waktu_dibuat terisi",
                     not teks(r["waktu_dibuat"])):
            alasan.append("waktu_dibuat kosong")
        if status == "selesai":
            catat.cek(t, "kelengkapan", "waktu_selesai terisi (status selesai)",
                      not teks(r["waktu_selesai"]))
        elif status in STATUS_TIKET:
            catat.cek(t, "konsistensi", "waktu_selesai kosong (tiket belum selesai)",
                      bool(teks(r["waktu_selesai"])))
        for kolom, waktu in (("waktu_respons", respons), ("waktu_selesai", selesai)):
            if dibuat and waktu and catat.cek(
                    t, "konsistensi", f"{kolom} >= waktu_dibuat", waktu < dibuat):
                alasan.append(f"{kolom} sebelum waktu_dibuat")

        batas = sla.get(kategori, {})
        batas_respons = batas.get("batas_respons_jam")
        batas_selesai = batas.get("batas_penyelesaian_jam")
        jam_respons = selisih_jam(dibuat, respons)
        jam_selesai = selisih_jam(dibuat, selesai) if status == "selesai" else None
        patuh_r = None if jam_respons is None or batas_respons is None \
            else jam_respons <= batas_respons
        patuh_s = None if jam_selesai is None or batas_selesai is None \
            else jam_selesai <= batas_selesai
        if patuh_r is False or patuh_s is False:
            status_sla = "tidak patuh"
        elif patuh_r and patuh_s:
            status_sla = "patuh"
        else:
            status_sla = "belum dinilai"

        data = {
            "order_id": order_id,
            "kategori_keluhan": kategori,
            "status_tiket": status,
            "waktu_dibuat": dibuat,
            "waktu_respons": respons,
            "waktu_selesai": selesai,
            "durasi_respons_jam": bulat(jam_respons),
            "durasi_selesai_jam": bulat(jam_selesai),
            "batas_respons_jam": batas_respons,
            "batas_penyelesaian_jam": batas_selesai,
            "patuh_respons": patuh_r,
            "patuh_penyelesaian": patuh_s,
            "status_sla": status_sla,
        }
        return data, alasan
    return validasi


def olah_sla(baris):
    """Kebijakan SLA harus benar seluruhnya; bila salah, ETL dihentikan."""
    sla = {}
    for r in baris:
        kategori = teks(r["kategori_keluhan"])
        try:
            respons = int(r["batas_respons_jam"])
            selesai = int(r["batas_penyelesaian_jam"])
        except (TypeError, ValueError):
            raise ValueError(f"Batas jam SLA tidak berupa angka: {kategori}")
        if not kategori or not teks(r["prioritas"]) or respons <= 0 or selesai <= 0:
            raise ValueError(f"Baris kebijakan SLA tidak lengkap: {kategori}")
        sla[kategori] = {
            "kategori_keluhan": kategori,
            "prioritas": teks(r["prioritas"]),
            "batas_respons_jam": respons,
            "batas_penyelesaian_jam": selesai,
            "source_file": r["source_file"],
        }
    return sla


# ---------------------------------------------------------------- gabung
def gabungkan(pesanan, ulasan, tiket):
    """
    LEFT JOIN (Pandas) pesanan -> ulasan terbaru, jumlah ulasan, jumlah tiket.
    Hasil tetap 1 baris per pesanan, sehingga nilai transaksi tidak berlipat.
    Ulasan terbaru: tanggal_ulasan paling akhir, lalu review_id terbesar.
    """
    df_pesanan = pd.DataFrame({"order_id": list(pesanan)})
    df_ulasan = pd.DataFrame(list(ulasan.values()), columns=[
        "order_id", "review_id", "rating", "kategori_penilaian", "tanggal_ulasan"])
    df_tiket = pd.DataFrame(list(tiket.values()), columns=["order_id", "ticket_id"])

    terbaru = (
        df_ulasan.sort_values(["tanggal_ulasan", "review_id"], na_position="first")
        .drop_duplicates("order_id", keep="last")
        .drop(columns="tanggal_ulasan")
        .rename(columns={"review_id": "review_id_terbaru", "rating": "rating_terbaru"})
    )
    jumlah_ulasan = df_ulasan.groupby("order_id").size().reset_index(name="jumlah_ulasan")
    jumlah_tiket = df_tiket.groupby("order_id").size().reset_index(name="jumlah_tiket")

    gabung = (
        df_pesanan.merge(terbaru, on="order_id", how="left")
        .merge(jumlah_ulasan, on="order_id", how="left")
        .merge(jumlah_tiket, on="order_id", how="left")
    )

    # Kembalikan ke tipe Python biasa (NaN -> None) agar bisa disimpan ke database
    hasil = {}
    for r in gabung.to_dict("records"):
        kosong = pd.isna(r["review_id_terbaru"])
        hasil[r["order_id"]] = {
            "review_id_terbaru": None if kosong else r["review_id_terbaru"],
            "rating_terbaru": None if kosong else int(r["rating_terbaru"]),
            "kategori_penilaian": None if kosong else r["kategori_penilaian"],
            "jumlah_ulasan": 0 if pd.isna(r["jumlah_ulasan"]) else int(r["jumlah_ulasan"]),
            "jumlah_tiket": 0 if pd.isna(r["jumlah_tiket"]) else int(r["jumlah_tiket"]),
        }
    return hasil


# ---------------------------------------------------------------- utama
def transformasi(mentah):
    catat = Pencatat()
    sla = olah_sla(mentah["sla"])

    pesanan = saring("pesanan", mentah["pesanan"], "order_id", validasi_pesanan, catat)
    semua_order = {teks(r["order_id"]) for r in mentah["pesanan"]}
    ulasan = saring("ulasan", mentah["ulasan"], "review_id",
                    buat_validasi_ulasan(semua_order, pesanan), catat)
    tiket = saring("tiket", mentah["tiket"], "ticket_id",
                   buat_validasi_tiket(semua_order, pesanan, sla), catat)

    ringkas = gabungkan(pesanan, ulasan, tiket)

    for order_id, p in pesanan.items():
        durasi = selisih = ketepatan = None
        kirim, terima = p["tanggal_pengiriman"], p["tanggal_diterima"]
        if p["status_pesanan"] == "diterima" and terima:
            if kirim:
                durasi = bulat((terima - kirim).total_seconds() / 86400)
            if p["estimasi_pengiriman"]:
                selisih = (terima.date() - p["estimasi_pengiriman"]).days
                ketepatan = "terlambat" if selisih > 0 else "tepat waktu"
        p.update({
            "durasi_pengiriman_hari": durasi,
            "selisih_estimasi_hari": selisih,
            "status_ketepatan": ketepatan,
            **ringkas[order_id],
        })

    return {
        "sla": list(sla.values()),
        "pesanan": list(pesanan.values()),
        "ulasan": list(ulasan.values()),
        "tiket": list(tiket.values()),
        "frekuensi": frekuensi_kata(ulasan.values()),
        "dq": catat.ringkasan_dq(),
        "tolak": catat.tolak,
    }
