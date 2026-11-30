-- 01_schema.sql
-- Lokasi: eds_project/sql/01_schema.sql
-- Membuat schema staging & analytics beserta seluruh tabel. Aman dijalankan berulang.

CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS analytics;

-- =====================================================================
-- STAGING: data mentah apa adanya (semua kolom TEXT), disimpan permanen
-- Kunci idempotensi staging: (source_file, row_num)
-- =====================================================================
CREATE TABLE IF NOT EXISTS staging.stg_pesanan (
    stg_id              BIGSERIAL PRIMARY KEY,
    source_file         TEXT        NOT NULL,
    row_num             INTEGER     NOT NULL,
    order_id            TEXT,
    customer_id         TEXT,
    tanggal_pesanan     TEXT,
    status_pesanan      TEXT,
    total_pembayaran    TEXT,
    tanggal_pengiriman  TEXT,
    tanggal_diterima    TEXT,
    estimasi_pengiriman TEXT,
    loaded_at           TIMESTAMP   NOT NULL DEFAULT now(),
    UNIQUE (source_file, row_num)
);

CREATE TABLE IF NOT EXISTS staging.stg_ulasan (
    stg_id          BIGSERIAL PRIMARY KEY,
    source_file     TEXT        NOT NULL,
    row_num         INTEGER     NOT NULL,
    review_id       TEXT,
    order_id        TEXT,
    rating          TEXT,
    judul_ulasan    TEXT,
    komentar        TEXT,
    tanggal_ulasan  TEXT,
    loaded_at       TIMESTAMP   NOT NULL DEFAULT now(),
    UNIQUE (source_file, row_num)
);

CREATE TABLE IF NOT EXISTS staging.stg_tiket (
    stg_id            BIGSERIAL PRIMARY KEY,
    source_file       TEXT        NOT NULL,
    row_num           INTEGER     NOT NULL,
    ticket_id         TEXT,
    order_id          TEXT,
    kategori_keluhan  TEXT,
    status_tiket      TEXT,
    waktu_dibuat      TEXT,
    waktu_respons     TEXT,
    waktu_selesai     TEXT,
    loaded_at         TIMESTAMP   NOT NULL DEFAULT now(),
    UNIQUE (source_file, row_num)
);

CREATE TABLE IF NOT EXISTS staging.stg_kebijakan_sla (
    stg_id                  BIGSERIAL PRIMARY KEY,
    source_file             TEXT      NOT NULL,
    row_num                 INTEGER   NOT NULL,
    kategori_keluhan        TEXT,
    prioritas               TEXT,
    batas_respons_jam       TEXT,
    batas_penyelesaian_jam  TEXT,
    loaded_at               TIMESTAMP NOT NULL DEFAULT now(),
    UNIQUE (source_file, row_num)
);

-- =====================================================================
-- ANALYTICS: data bersih & terintegrasi (UPSERT berdasarkan primary key)
-- =====================================================================

-- Tabel referensi SLA hasil ekstraksi PDF
CREATE TABLE IF NOT EXISTS analytics.dim_kebijakan_sla (
    kategori_keluhan        TEXT PRIMARY KEY,
    prioritas               TEXT    NOT NULL,
    batas_respons_jam       INTEGER NOT NULL CHECK (batas_respons_jam > 0),
    batas_penyelesaian_jam  INTEGER NOT NULL CHECK (batas_penyelesaian_jam > 0),
    updated_at              TIMESTAMP NOT NULL DEFAULT now()
);

-- Tabel pesanan utama (1 baris per order_id, tanpa penggandaan nilai transaksi)
CREATE TABLE IF NOT EXISTS analytics.pesanan (
    order_id                 TEXT PRIMARY KEY,
    customer_id              TEXT,
    tanggal_pesanan          TIMESTAMP,
    status_pesanan           TEXT NOT NULL
        CHECK (status_pesanan IN ('diproses','dikirim','diterima','dibatalkan')),
    total_pembayaran         NUMERIC(14,2) CHECK (total_pembayaran > 0),
    tanggal_pengiriman       TIMESTAMP,
    tanggal_diterima         TIMESTAMP,
    estimasi_pengiriman      DATE,
    durasi_pengiriman_hari   NUMERIC(6,2),
    selisih_estimasi_hari    INTEGER,          -- positif = terlambat
    status_ketepatan         TEXT CHECK (status_ketepatan IN ('tepat waktu','terlambat')),
    review_id_terbaru        TEXT,
    rating_terbaru           INTEGER CHECK (rating_terbaru BETWEEN 1 AND 5),
    kategori_penilaian       TEXT CHECK (kategori_penilaian IN ('positif','netral','negatif')),
    jumlah_ulasan            INTEGER NOT NULL DEFAULT 0,
    jumlah_tiket             INTEGER NOT NULL DEFAULT 0,
    updated_at               TIMESTAMP NOT NULL DEFAULT now()
);

-- Semua ulasan tetap tersimpan utuh (independen dari pesanan utama)
CREATE TABLE IF NOT EXISTS analytics.ulasan (
    review_id           TEXT PRIMARY KEY,
    order_id            TEXT NOT NULL REFERENCES analytics.pesanan(order_id),
    rating              INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    kategori_penilaian  TEXT NOT NULL CHECK (kategori_penilaian IN ('positif','netral','negatif')),
    judul_ulasan        TEXT,
    komentar            TEXT,
    komentar_bersih     TEXT,
    tanggal_ulasan      TIMESTAMP,
    updated_at          TIMESTAMP NOT NULL DEFAULT now()
);

-- Semua tiket tetap tersimpan utuh + hasil perhitungan SLA
CREATE TABLE IF NOT EXISTS analytics.tiket (
    ticket_id               TEXT PRIMARY KEY,
    order_id                TEXT NOT NULL REFERENCES analytics.pesanan(order_id),
    kategori_keluhan        TEXT NOT NULL REFERENCES analytics.dim_kebijakan_sla(kategori_keluhan),
    status_tiket            TEXT NOT NULL CHECK (status_tiket IN ('baru','diproses','selesai')),
    waktu_dibuat            TIMESTAMP NOT NULL,
    waktu_respons           TIMESTAMP,
    waktu_selesai           TIMESTAMP,
    durasi_respons_jam      NUMERIC(8,2),
    durasi_selesai_jam      NUMERIC(8,2),
    batas_respons_jam       INTEGER,
    batas_penyelesaian_jam  INTEGER,
    patuh_respons           BOOLEAN,
    patuh_penyelesaian      BOOLEAN,
    status_sla              TEXT CHECK (status_sla IN ('patuh','tidak patuh','belum dinilai')),
    updated_at              TIMESTAMP NOT NULL DEFAULT now()
);

-- Hasil frekuensi kata (top 20 per kategori penilaian), di-refresh tiap run
CREATE TABLE IF NOT EXISTS analytics.frekuensi_kata (
    kategori_penilaian  TEXT NOT NULL CHECK (kategori_penilaian IN ('positif','netral','negatif')),
    kata                TEXT NOT NULL,
    frekuensi           INTEGER NOT NULL,
    peringkat           INTEGER NOT NULL,
    updated_at          TIMESTAMP NOT NULL DEFAULT now(),
    PRIMARY KEY (kategori_penilaian, kata)
);

-- =====================================================================
-- METADATA: log ETL, hasil validasi kualitas data, baris yang ditolak
-- =====================================================================
CREATE TABLE IF NOT EXISTS analytics.etl_run_log (
    run_id          BIGSERIAL PRIMARY KEY,
    mulai           TIMESTAMP NOT NULL DEFAULT now(),
    selesai         TIMESTAMP,
    status          TEXT NOT NULL DEFAULT 'berjalan'
        CHECK (status IN ('berjalan','sukses','gagal','tidak ada berkas baru')),
    mode            TEXT,                 -- 'awal' atau 'mikro-batch'
    berkas_diproses TEXT,
    baris_dibaca    INTEGER DEFAULT 0,
    baris_dimuat    INTEGER DEFAULT 0,
    baris_ditolak   INTEGER DEFAULT 0,
    pesan           TEXT
);

CREATE TABLE IF NOT EXISTS analytics.dq_hasil (
    dq_id             BIGSERIAL PRIMARY KEY,
    run_id            BIGINT REFERENCES analytics.etl_run_log(run_id),
    tabel             TEXT NOT NULL,
    dimensi           TEXT NOT NULL
        CHECK (dimensi IN ('kelengkapan','konsistensi','keunikan','validitas')),
    aturan            TEXT NOT NULL,
    jumlah_diperiksa  INTEGER NOT NULL,
    jumlah_gagal      INTEGER NOT NULL,
    persen_lolos      NUMERIC(5,2) NOT NULL,
    diperiksa_pada    TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS analytics.dq_reject (
    reject_id   BIGSERIAL PRIMARY KEY,
    run_id      BIGINT REFERENCES analytics.etl_run_log(run_id),
    tabel       TEXT NOT NULL,
    kunci       TEXT,
    alasan      TEXT NOT NULL,
    data_mentah JSONB,
    dicatat_pada TIMESTAMP NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ulasan_order  ON analytics.ulasan(order_id);
CREATE INDEX IF NOT EXISTS idx_tiket_order   ON analytics.tiket(order_id);
CREATE INDEX IF NOT EXISTS idx_pesanan_tgl   ON analytics.pesanan(tanggal_pesanan);

-- View metadata kebaruan untuk dashboard (kelompok 9)
CREATE OR REPLACE VIEW analytics.v_metadata_kebaruan AS
SELECT
    (SELECT max(selesai) FROM analytics.etl_run_log WHERE status = 'sukses') AS etl_terakhir,
    (SELECT count(*)     FROM analytics.etl_run_log WHERE mode = 'mikro-batch'
                           AND status = 'sukses')                             AS jumlah_run_mikro_batch,
    (SELECT coalesce(sum(baris_dimuat),0) FROM analytics.etl_run_log
       WHERE mode = 'mikro-batch' AND status = 'sukses')                      AS baris_mikro_batch,
    (SELECT count(*) FROM analytics.pesanan)                                  AS total_pesanan,
    (SELECT count(*) FROM analytics.ulasan)                                   AS total_ulasan,
    (SELECT count(*) FROM analytics.tiket)                                    AS total_tiket;
