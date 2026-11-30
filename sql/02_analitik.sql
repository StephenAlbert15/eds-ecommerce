-- 02_analitik.sql
-- Lokasi: eds_project/sql/02_analitik.sql
-- Query analitik untuk 9 kelompok dasbor (Tabel 4.5 proposal).
-- Semua query hanya membaca schema analytics.
-- Setiap query diawali baris "-- name" (dipakai oleh src/jalankan_query.py).

-- =====================================================================
-- 1. RINGKASAN PESANAN
-- =====================================================================
-- name 1a Total pesanan dan nilai transaksi
SELECT
    count(*)              AS total_pesanan,
    sum(total_pembayaran) AS nilai_semua_pesanan,
    sum(total_pembayaran) FILTER (WHERE status_pesanan <> 'dibatalkan')
                          AS nilai_tanpa_dibatalkan
FROM analytics.pesanan;

-- name 1b Tren pesanan per bulan
SELECT
    date_trunc('month', tanggal_pesanan)::date AS bulan,
    count(*)                                   AS jumlah_pesanan,
    sum(total_pembayaran) FILTER (WHERE status_pesanan <> 'dibatalkan')
                                               AS nilai_tanpa_dibatalkan
FROM analytics.pesanan
GROUP BY 1
ORDER BY 1;

-- =====================================================================
-- 2. STATUS PESANAN
-- =====================================================================
-- name 2 Distribusi status pesanan
SELECT
    status_pesanan,
    count(*)                                           AS jumlah,
    round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS persen
FROM analytics.pesanan
GROUP BY status_pesanan
ORDER BY jumlah DESC;

-- =====================================================================
-- 3. KINERJA PENGIRIMAN (hanya pesanan berstatus diterima)
-- =====================================================================
-- name 3a Rata-rata durasi pengiriman
SELECT
    count(durasi_pengiriman_hari)          AS pesanan_dihitung,
    round(avg(durasi_pengiriman_hari), 2)  AS rata_durasi_hari
FROM analytics.pesanan;

-- name 3b Tepat waktu dibanding terlambat
SELECT
    status_ketepatan,
    count(*)                                           AS jumlah,
    round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS persen
FROM analytics.pesanan
WHERE status_ketepatan IS NOT NULL
GROUP BY status_ketepatan
ORDER BY jumlah DESC;

-- =====================================================================
-- 4. KEPUASAN PELANGGAN (semua ulasan valid)
-- =====================================================================
-- name 4a Rata-rata rating
SELECT
    count(*)              AS jumlah_ulasan,
    round(avg(rating), 2) AS rata_rating
FROM analytics.ulasan;

-- name 4b Distribusi rating 1 sampai 5
SELECT
    s.rating,
    count(u.review_id) AS jumlah,
    round(100.0 * count(u.review_id) / nullif(sum(count(u.review_id)) OVER (), 0), 1)
                       AS persen
FROM generate_series(1, 5) AS s(rating)
LEFT JOIN analytics.ulasan u ON u.rating = s.rating
GROUP BY s.rating
ORDER BY s.rating;

-- name 4c Proporsi positif, netral, negatif
SELECT
    kategori_penilaian,
    count(*)                                           AS jumlah,
    round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS persen
FROM analytics.ulasan
GROUP BY kategori_penilaian
ORDER BY jumlah DESC;

-- =====================================================================
-- 5. ANALISIS KOMENTAR (20 kata teratas per kategori)
-- =====================================================================
-- name 5a Kata teratas ulasan positif
SELECT peringkat, kata, frekuensi
FROM analytics.frekuensi_kata
WHERE kategori_penilaian = 'positif'
ORDER BY peringkat;

-- name 5b Kata teratas ulasan netral
SELECT peringkat, kata, frekuensi
FROM analytics.frekuensi_kata
WHERE kategori_penilaian = 'netral'
ORDER BY peringkat;

-- name 5c Kata teratas ulasan negatif
SELECT peringkat, kata, frekuensi
FROM analytics.frekuensi_kata
WHERE kategori_penilaian = 'negatif'
ORDER BY peringkat;

-- =====================================================================
-- 6. VOLUME KELUHAN
-- =====================================================================
-- name 6a Jumlah tiket
SELECT
    count(*)                 AS jumlah_tiket,
    count(DISTINCT order_id) AS pesanan_bertiket
FROM analytics.tiket;

-- name 6b Distribusi kategori keluhan
SELECT
    k.kategori_keluhan,
    count(t.ticket_id) AS jumlah,
    round(100.0 * count(t.ticket_id) / nullif(sum(count(t.ticket_id)) OVER (), 0), 1)
                       AS persen
FROM analytics.dim_kebijakan_sla k
LEFT JOIN analytics.tiket t ON t.kategori_keluhan = k.kategori_keluhan
GROUP BY k.kategori_keluhan
ORDER BY jumlah DESC, k.kategori_keluhan;

-- name 6c Distribusi status tiket
SELECT
    status_tiket,
    count(*)                                           AS jumlah,
    round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS persen
FROM analytics.tiket
GROUP BY status_tiket
ORDER BY jumlah DESC;

-- =====================================================================
-- 7. KEPATUHAN SLA TIKET
-- Persentase patuh dihitung dari tiket yang SUDAH bisa dinilai.
-- =====================================================================
-- name 7a Ringkasan SLA
SELECT
    round(avg(durasi_respons_jam), 2) AS rata_respons_jam,
    round(avg(durasi_selesai_jam), 2) AS rata_selesai_jam,
    round(100.0 * count(*) FILTER (WHERE patuh_respons)
          / nullif(count(patuh_respons), 0), 1)      AS persen_patuh_respons,
    round(100.0 * count(*) FILTER (WHERE patuh_penyelesaian)
          / nullif(count(patuh_penyelesaian), 0), 1) AS persen_patuh_selesai,
    round(100.0 * count(*) FILTER (WHERE status_sla = 'patuh')
          / nullif(count(*) FILTER (WHERE status_sla <> 'belum dinilai'), 0), 1)
                                                     AS persen_patuh_sla,
    count(*) FILTER (WHERE status_sla = 'belum dinilai') AS belum_dinilai
FROM analytics.tiket;

-- name 7b SLA per kategori keluhan
SELECT
    k.kategori_keluhan,
    count(t.ticket_id)                  AS jumlah_tiket,
    k.batas_respons_jam                 AS batas_respons,
    round(avg(t.durasi_respons_jam), 2) AS rata_respons,
    k.batas_penyelesaian_jam            AS batas_selesai,
    round(avg(t.durasi_selesai_jam), 2) AS rata_selesai,
    round(100.0 * count(*) FILTER (WHERE t.status_sla = 'patuh')
          / nullif(count(*) FILTER (WHERE t.status_sla IN ('patuh', 'tidak patuh')), 0), 1)
                                        AS persen_patuh_sla
FROM analytics.dim_kebijakan_sla k
LEFT JOIN analytics.tiket t ON t.kategori_keluhan = k.kategori_keluhan
GROUP BY k.kategori_keluhan, k.batas_respons_jam, k.batas_penyelesaian_jam
ORDER BY persen_patuh_sla, k.kategori_keluhan;

-- =====================================================================
-- 8. ANALISIS SILANG: keterlambatan terhadap rating dan tiket
-- Memakai tabel pesanan (1 baris per pesanan, rating = ulasan terbaru).
-- =====================================================================
-- name 8a Perbandingan tepat waktu dan terlambat
SELECT
    status_ketepatan,
    count(*)                      AS jumlah_pesanan,
    count(rating_terbaru)         AS pesanan_berulasan,
    round(avg(rating_terbaru), 2) AS rata_rating,
    round(100.0 * count(*) FILTER (WHERE kategori_penilaian = 'negatif')
          / nullif(count(rating_terbaru), 0), 1) AS persen_ulasan_negatif,
    count(*) FILTER (WHERE jumlah_tiket > 0)     AS pesanan_bertiket,
    round(100.0 * count(*) FILTER (WHERE jumlah_tiket > 0) / count(*), 1)
                                                 AS persen_bertiket
FROM analytics.pesanan
WHERE status_ketepatan IS NOT NULL
GROUP BY status_ketepatan
ORDER BY status_ketepatan;

-- name 8b Koefisien korelasi dengan keterlambatan
-- terlambat bernilai 1, tepat waktu bernilai 0. Rentang hasil -1 sampai 1.
SELECT
    round(corr((status_ketepatan = 'terlambat')::int, rating_terbaru)::numeric, 3)
        AS korelasi_terlambat_vs_rating,
    round(corr((status_ketepatan = 'terlambat')::int, (jumlah_tiket > 0)::int)::numeric, 3)
        AS korelasi_terlambat_vs_tiket
FROM analytics.pesanan
WHERE status_ketepatan IS NOT NULL;

-- =====================================================================
-- 9. METADATA KEBARUAN
-- =====================================================================
-- name 9 Waktu ETL terakhir dan rekaman mikro-batch
SELECT etl_terakhir, jumlah_run_mikro_batch, baris_mikro_batch
FROM analytics.v_metadata_kebaruan;
