# Enterprise Data System untuk Analisis Pesanan dan Kepuasan Pelanggan pada E-Commerce

Proyek Akhir Enterprise Data System (EDS)
Stephen Albert (23.K1.0061) - Teknik Informatika, Universitas Katolik Soegijapranata

Sistem ini mengintegrasikan 4 berkas simulasi (2 CSV, 1 JSON, 1 PDF) ke PostgreSQL
melalui pipeline ETL Python, lalu menampilkannya pada dasbor Metabase. Pembaruan
data berkala dijalankan sebagai mikro-batch lewat Windows Task Scheduler.
Seluruh data adalah data simulasi buatan sendiri.

## Arsitektur singkat

```
data/source (CSV, JSON, PDF) --> ETL Python --> PostgreSQL (staging -> analytics) --> Metabase
data/incoming (berkas baru) --> Task Scheduler tiap 5 menit --> mikrobatch.py --> data/processed
```

## Struktur folder

| Folder / berkas | Isi |
|---|---|
| `data/source` | 4 berkas simulasi (pesanan, ulasan, tiket, kebijakan SLA) |
| `data/incoming`, `processed`, `failed` | Folder masuk mikro-batch (dibuat otomatis, tidak ikut Git) |
| `sql/01_schema.sql` | Skema database: `staging`, `analytics`, role, hak akses |
| `sql/02_analitik.sql` | 19 query analitik (9 kelompok dasbor) |
| `src/` | Skrip ETL, mikro-batch, dasbor, dan pengujian |
| `scripts/` | Pembuat dataset dan skrip Task Scheduler (PowerShell) |
| `docs/hasil_pengujian.txt` | Hasil pengujian sistem |
| `.env.example` | Contoh isi `.env` (tanpa nilai rahasia) |

## Prasyarat

- Windows 10/11
- Python 3.12 (disarankan; Python 3.14 tidak punya paket biner pandas 2.2.3)
- PostgreSQL 15 atau 16, berjalan di `localhost:5432`
- Java (JRE 25) dan `metabase.jar` dari metabase.com (untuk dasbor)
- Git

## Instalasi

Jalankan di PowerShell, dari folder proyek.

**1. Ambil kode dan buat lingkungan Python**

```powershell
git clone https://github.com/StephenAlbert15/eds-ecommerce.git
cd eds-ecommerce
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -c "import nltk; nltk.download('stopwords')"
```

**2. Buat file `.env`**

Salin `.env.example` menjadi `.env`, lalu isi semua nilainya:

```
DB_HOST=localhost
DB_PORT=5432
DB_NAME=eds_db
PG_SUPERUSER=postgres
PG_SUPERUSER_PASSWORD=<password postgres dari installer>
EDS_ADMIN_PASSWORD=<password baru untuk eds_admin>
EDS_ANALYST_PASSWORD=<password baru untuk eds_analyst>
METABASE_RO_PASSWORD=<password baru untuk metabase_ro>
```

Simpan tanpa BOM (misalnya dengan editor teks yang menyimpan UTF-8 biasa).
Jangan pernah meng-commit `.env`; berkas ini sudah ada di `.gitignore`.

**3. Buat database, role, dan tabel**

```powershell
python .\src\create_db.py
python .\src\check_db.py
```

`check_db.py` harus melaporkan semua pemeriksaan lulus.

**4. Siapkan data sumber** (opsional; berkas sudah tersedia di `data/source`)

```powershell
python .\scripts\generate_dataset.py
python .\scripts\check_dataset.py
```

**5. Jalankan ETL awal**

```powershell
python .\src\etl.py
```

Hasil yang diharapkan: dibaca 579, dimuat 561, ditolak 18; jalankan dua kali,
jumlah data tidak berubah (idempotent).

**6. Jalankan query analitik** (opsional)

```powershell
python .\src\jalankan_query.py
```

Hasil ditulis ke `logs/hasil_analitik.txt`.

## Dasbor Metabase

1. Jalankan Metabase dari folder `metabase.jar`: `java -jar metabase.jar`
   (jendela harus tetap terbuka), lalu buka `http://localhost:3000`.
2. Tambahkan koneksi PostgreSQL: host `localhost`, port `5432`, database `eds_db`,
   user `metabase_ro`, dan batasi pada schema `analytics`.
3. Bangun dasbor otomatis:

```powershell
python .\src\buat_dashboard.py
```

Skrip meminta email dan password akun Metabase Anda, lalu membuat koleksi
"Proyek EDS" dan dasbor "Analisis Pesanan dan Kepuasan Pelanggan" (28 grafik,
9 kelompok). Aman dijalankan ulang.

## Mikro-batch (Windows Task Scheduler)

Letakkan berkas baru di `data/incoming` dengan nama:

- `pesanan_<stempel>.csv`
- `ulasan_<stempel>.csv`
- `tiket_<stempel>.json`

Contoh stempel: `20261201_063030`. Berkas dengan ID yang sudah ada akan
memperbarui data lama (UPSERT).

Uji manual, lalu daftarkan tugas tiap 5 menit:

```powershell
python .\src\buat_batch_uji.py
python .\src\mikrobatch.py
.\scripts\daftar_task.ps1
```

Tugas bernama `EDS_Mikrobatch` berjalan selama pengguna login. Hapus dengan
`.\scripts\hapus_task.ps1`. Log pemuatan ada di `logs/mikrobatch.log` dan tabel
`analytics.etl_run_log`. Berkas sukses dipindah ke `data/processed`, berkas
gagal ke `data/failed`.

## Pengujian

Hentikan tugas terjadwal dulu, jalankan pengujian, lalu daftarkan kembali:

```powershell
.\scripts\hapus_task.ps1
python .\src\uji_sistem.py
.\scripts\daftar_task.ps1
```

Pengujian mencakup idempotensi ETL, skenario mikro-batch, ringkasan kualitas
data (kelengkapan, konsistensi, keunikan, validitas), dan hak akses (RBAC).
Hasil lengkap disimpan di `logs/hasil_pengujian.txt` (contoh hasil: `docs/hasil_pengujian.txt`).
Catatan: pengujian menambah satu paket uji ke database.

## Tata kelola data (ringkas)

| Aspek | Penerapan |
|---|---|
| Role database | `eds_admin` (penuh, dipakai ETL), `eds_analyst` dan `metabase_ro` (baca `analytics` saja) |
| Staging | Data mentah disimpan permanen sebagai bahan audit dan rebuild |
| Baris tidak valid | Tidak dimuat ke `analytics`, dicatat di `analytics.dq_reject` |
| Metadata | `analytics.etl_run_log`, `analytics.dq_hasil`, dan view `analytics.v_metadata_kebaruan` |

## Catatan

- Data 100% simulasi; tidak memakai dataset publik.
- Dengan 18 baris ditolak, `analytics.pesanan` berisi 295 pesanan dari 300 rancangan
  awal (220 berstatus diterima dari 225). Ini hasil dari validasi kualitas data.
