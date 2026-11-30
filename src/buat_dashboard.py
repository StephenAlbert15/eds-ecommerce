"""
buat_dashboard.py
Lokasi: eds_project/src/buat_dashboard.py

Tahap 10: menyusun dasbor Metabase (9 kelompok, Tabel 4.5 proposal) lewat
API Metabase. Query diambil dari sql/02_analitik.sql.
Syarat: Metabase sedang berjalan dan database "EDS E-Commerce" sudah tersambung.

    python .\\src\\buat_dashboard.py

Aman dijalankan ulang: grafik dengan nama sama diperbarui, tidak digandakan.
Email dan password Metabase hanya diketik saat dijalankan, tidak disimpan.
"""
import getpass
import json
import sys
import urllib.error
import urllib.request

import config
from jalankan_query import BERKAS_SQL, baca_query

URL_METABASE = "http://localhost:3000"
NAMA_DATABASE = "EDS E-Commerce"
NAMA_KOLEKSI = "Proyek EDS"
NAMA_DASBOR = "Analisis Pesanan dan Kepuasan Pelanggan"


# ------------------------------------------------------------ bentuk grafik
def angka(kolom):
    return "scalar", {"scalar.field": kolom}


def lingkaran(dimensi, metrik):
    return "pie", {"pie.dimension": dimensi, "pie.metric": metrik}


def label(kolom):
    """Ubah nama kolom database menjadi tulisan yang enak dibaca."""
    return LABEL.get(kolom, kolom.replace("_", " ").title())


def grafik(jenis, dimensi, metrik):
    return jenis, {
        "graph.dimensions": [dimensi], "graph.metrics": [metrik],
        "graph.x_axis.title_text": label(dimensi),
        "graph.y_axis.title_text": label(metrik),
    }


LABEL = {
    "nilai_tanpa_dibatalkan": "Nilai Transaksi (Rp)",
    "rata_rating": "Rata-rata Rating",
    "persen_bertiket": "Pesanan Bertiket (%)",
    "batas_respons": "Batas Respons (jam)",
    "rata_respons": "Rata-rata Respons (jam)",
    "batas_selesai": "Batas Selesai (jam)",
    "rata_selesai": "Rata-rata Selesai (jam)",
    "persen_patuh_sla": "Patuh SLA (%)",
    "persen_ulasan_negatif": "Ulasan Negatif (%)",
    "korelasi_terlambat_vs_rating": "Terlambat vs Rating",
    "korelasi_terlambat_vs_tiket": "Terlambat vs Tiket",
}

TABEL = ("table", {})

# Tiap kelompok berisi baris; tiap grafik: (kode query, nama, bentuk, lebar, tinggi)
# Lebar penuh dasbor = 24.
DASBOR = [
    ("1. Ringkasan Pesanan", [
        [("1a", "Total Pesanan", angka("total_pesanan"), 6, 3),
         ("1a", "Nilai Transaksi tanpa Dibatalkan (Rp)",
          angka("nilai_tanpa_dibatalkan"), 9, 3),
         ("1a", "Nilai Semua Pesanan (Rp)", angka("nilai_semua_pesanan"), 9, 3)],
        [("1b", "Tren Jumlah Pesanan per Bulan",
          grafik("line", "bulan", "jumlah_pesanan"), 12, 6),
         ("1b", "Tren Nilai Transaksi per Bulan (tanpa Dibatalkan)",
          grafik("bar", "bulan", "nilai_tanpa_dibatalkan"), 12, 6)],
    ]),
    ("2. Status Pesanan", [
        [("2", "Distribusi Status Pesanan",
          lingkaran("status_pesanan", "jumlah"), 24, 6)],
    ]),
    ("3. Kinerja Pengiriman", [
        [("3a", "Rata-rata Durasi Pengiriman (hari)",
          angka("rata_durasi_hari"), 12, 6),
         ("3b", "Tepat Waktu dan Terlambat",
          lingkaran("status_ketepatan", "jumlah"), 12, 6)],
    ]),
    ("4. Kepuasan Pelanggan", [
        [("4a", "Rata-rata Rating", angka("rata_rating"), 6, 6),
         ("4b", "Distribusi Rating 1 sampai 5",
          grafik("bar", "rating", "jumlah"), 10, 6),
         ("4c", "Proporsi Positif, Netral, Negatif",
          lingkaran("kategori_penilaian", "jumlah"), 8, 6)],
    ]),
    ("5. Analisis Komentar", [
        [("5a", "Kata Teratas Ulasan Positif",
          grafik("row", "kata", "frekuensi"), 8, 15),
         ("5b", "Kata Teratas Ulasan Netral",
          grafik("row", "kata", "frekuensi"), 8, 15),
         ("5c", "Kata Teratas Ulasan Negatif",
          grafik("row", "kata", "frekuensi"), 8, 15)],
    ]),
    ("6. Volume Keluhan", [
        [("6a", "Jumlah Tiket Keluhan", angka("jumlah_tiket"), 6, 6),
         ("6b", "Distribusi Kategori Keluhan",
          grafik("row", "kategori_keluhan", "jumlah"), 10, 6),
         ("6c", "Status Tiket", lingkaran("status_tiket", "jumlah"), 8, 6)],
    ]),
    ("7. Kepatuhan SLA Tiket", [
        [("7a", "Rata-rata Waktu Respons (jam)", angka("rata_respons_jam"), 8, 3),
         ("7a", "Rata-rata Waktu Penyelesaian (jam)",
          angka("rata_selesai_jam"), 8, 3),
         ("7a", "Tiket Patuh SLA (persen)", angka("persen_patuh_sla"), 8, 3)],
        [("7b", "SLA per Kategori Keluhan", TABEL, 24, 8)],
    ]),
    ("8. Analisis Silang", [
        [("8a", "Rata-rata Rating menurut Ketepatan",
          grafik("bar", "status_ketepatan", "rata_rating"), 12, 6),
         ("8a", "Pesanan Bertiket menurut Ketepatan (persen)",
          grafik("bar", "status_ketepatan", "persen_bertiket"), 12, 6)],
        [("8a", "Rincian Tepat Waktu dan Terlambat", TABEL, 24, 5)],
        [("8b", "Koefisien Korelasi Keterlambatan", TABEL, 24, 4)],
    ]),
    ("9. Metadata Kebaruan", [
        [("9", "ETL Terakhir", angka("etl_terakhir"), 12, 3),
         ("9", "Jumlah Run Mikro-batch", angka("jumlah_run_mikro_batch"), 6, 3),
         ("9", "Rekaman dari Mikro-batch", angka("baris_mikro_batch"), 6, 3)],
    ]),
]


# ------------------------------------------------------------ API Metabase
class Metabase:
    def __init__(self, alamat):
        self.alamat = alamat
        self.sesi = None

    def kirim(self, metode, jalur, isi=None):
        kepala = {"Content-Type": "application/json"}
        if self.sesi:
            kepala["X-Metabase-Session"] = self.sesi
        data = None if isi is None else json.dumps(isi).encode("utf-8")
        permintaan = urllib.request.Request(
            self.alamat + jalur, data=data, headers=kepala, method=metode)
        try:
            with urllib.request.urlopen(permintaan, timeout=120) as jawaban:
                badan = jawaban.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            rincian = error.read().decode("utf-8", errors="replace")[:600]
            raise RuntimeError(f"{metode} {jalur} -> HTTP {error.code}: {rincian}")
        except urllib.error.URLError as error:
            raise RuntimeError(
                f"Metabase tidak bisa dihubungi di {self.alamat} ({error.reason})")
        return json.loads(badan) if badan else None


def daftar(jawaban):
    """Sebagian endpoint membalas list, sebagian {'data': [...]}."""
    return jawaban["data"] if isinstance(jawaban, dict) else jawaban


def cari_database(mb):
    semua = daftar(mb.kirim("GET", "/api/database"))
    for d in semua:
        if d["name"] == NAMA_DATABASE:
            return d["id"]
    nama = ", ".join(d["name"] for d in semua)
    raise RuntimeError(f"Database '{NAMA_DATABASE}' tidak ada. Yang ada: {nama}")


def siapkan_koleksi(mb):
    for k in daftar(mb.kirim("GET", "/api/collection")):
        if k.get("name") == NAMA_KOLEKSI and not k.get("archived"):
            return k["id"]
    return mb.kirim("POST", "/api/collection", {"name": NAMA_KOLEKSI})["id"]


def isi_koleksi(mb, id_koleksi):
    jawaban = mb.kirim(
        "GET", f"/api/collection/{id_koleksi}/items?models=card&models=dashboard")
    return {(i["model"], i["name"]): i["id"] for i in daftar(jawaban)}


def simpan_kartu(mb, lama, id_db, id_koleksi, nama, query, bentuk):
    tampilan, pengaturan = bentuk
    isi = {
        "name": nama,
        "type": "question",
        "display": tampilan,
        "visualization_settings": pengaturan,
        "collection_id": id_koleksi,
        "dataset_query": {
            "database": id_db,
            "type": "native",
            "native": {"query": query},
        },
    }
    if ("card", nama) in lama:
        id_kartu = lama[("card", nama)]
        mb.kirim("PUT", f"/api/card/{id_kartu}", isi)
    else:
        id_kartu = mb.kirim("POST", "/api/card", isi)["id"]

    # Jalankan grafik sekali untuk memastikan query dan nama kolomnya benar
    hasil = mb.kirim("POST", f"/api/card/{id_kartu}/query", {})
    if hasil.get("status") != "completed":
        raise RuntimeError(f"Query '{nama}' gagal: {hasil.get('error')}")
    nama_kolom = [c["name"] for c in hasil["data"]["cols"]]
    kolom = set(nama_kolom)
    dipakai = []
    for kunci in ("scalar.field", "pie.dimension", "pie.metric",
                  "graph.dimensions", "graph.metrics"):
        nilai = pengaturan.get(kunci, [])
        dipakai += nilai if isinstance(nilai, list) else [nilai]
    kurang = [k for k in dipakai if k not in kolom]
    if kurang:
        raise RuntimeError(f"Grafik '{nama}': kolom {kurang} tidak ada")
    if tampilan == "table":
        # beri judul kolom yang mudah dibaca
        isi["visualization_settings"] = {"column_settings": {
            json.dumps(["name", k], separators=(",", ":")): {"column_title": label(k)}
            for k in nama_kolom}}
        mb.kirim("PUT", f"/api/card/{id_kartu}", isi)
    print(f"  [OK] {nama} ({len(hasil['data']['rows'])} baris)")
    return id_kartu


def judul(teks, baris, nomor):
    """Kartu judul kelompok di dasbor."""
    return {
        "id": nomor, "card_id": None, "row": baris, "col": 0,
        "size_x": 24, "size_y": 1, "parameter_mappings": [],
        "visualization_settings": {
            "virtual_card": {
                "name": None, "display": "heading", "dataset_query": {},
                "visualization_settings": {}, "archived": False},
            "text": teks,
            "dashcard.background": False,
        },
    }


def main():
    query = {kode: sql for kode, _, sql in baca_query(BERKAS_SQL)}
    mb = Metabase(URL_METABASE)

    print("Login ke Metabase (akun yang kamu buat saat setup)")
    email = input("  Email    : ").strip()
    password = getpass.getpass("  Password : ")
    mb.sesi = mb.kirim("POST", "/api/session",
                       {"username": email, "password": password})["id"]

    id_db = cari_database(mb)
    id_koleksi = siapkan_koleksi(mb)
    lama = isi_koleksi(mb, id_koleksi)

    kartu_dasbor, baris, nomor = [], 0, -1
    for nama_kelompok, daftar_baris in DASBOR:
        print(f"\n{nama_kelompok}")
        kartu_dasbor.append(judul(nama_kelompok, baris, nomor))
        baris, nomor = baris + 1, nomor - 1
        for satu_baris in daftar_baris:
            kolom = 0
            for kode, nama, bentuk, lebar, tinggi in satu_baris:
                id_kartu = simpan_kartu(
                    mb, lama, id_db, id_koleksi, nama, query[kode], bentuk)
                kartu_dasbor.append({
                    "id": nomor, "card_id": id_kartu, "row": baris, "col": kolom,
                    "size_x": lebar, "size_y": tinggi,
                    "parameter_mappings": [], "visualization_settings": {},
                })
                kolom, nomor = kolom + lebar, nomor - 1
            baris += max(g[4] for g in satu_baris)

    id_dasbor = lama.get(("dashboard", NAMA_DASBOR))
    if id_dasbor is None:
        id_dasbor = mb.kirim("POST", "/api/dashboard", {
            "name": NAMA_DASBOR, "collection_id": id_koleksi,
            "description": "Proyek akhir EDS - data simulasi e-commerce"})["id"]
    mb.kirim("PUT", f"/api/dashboard/{id_dasbor}", {"dashcards": kartu_dasbor})

    jumlah = sum(1 for k in kartu_dasbor if k["card_id"])
    print(f"\nHASIL: dasbor selesai ({jumlah} grafik, {len(DASBOR)} kelompok)")
    print(f"Buka  : {URL_METABASE}/dashboard/{id_dasbor}")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        print(f"\nHASIL: GAGAL -> {error}")
        sys.exit(1)
