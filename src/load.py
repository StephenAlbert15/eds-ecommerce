"""
load.py
Lokasi: eds_project/src/load.py

Tahap LOAD: simpan data mentah ke staging, UPSERT ke analytics,
serta catat log ETL, hasil kualitas data, dan baris yang ditolak.
"""
import json

from sqlalchemy import text

from extract import KOLOM

TABEL_STAGING = {
    "pesanan": "staging.stg_pesanan",
    "ulasan": "staging.stg_ulasan",
    "tiket": "staging.stg_tiket",
    "sla": "staging.stg_kebijakan_sla",
}

# nama data -> (tabel tujuan, primary key, daftar kolom)
TABEL_ANALYTICS = {
    "sla": ("analytics.dim_kebijakan_sla", "kategori_keluhan", KOLOM["sla"]),
    "pesanan": ("analytics.pesanan", "order_id", KOLOM["pesanan"] + [
        "durasi_pengiriman_hari", "selisih_estimasi_hari", "status_ketepatan",
        "review_id_terbaru", "rating_terbaru", "kategori_penilaian",
        "jumlah_ulasan", "jumlah_tiket"]),
    "ulasan": ("analytics.ulasan", "review_id", KOLOM["ulasan"] + [
        "kategori_penilaian", "komentar_bersih"]),
    "tiket": ("analytics.tiket", "ticket_id", KOLOM["tiket"] + [
        "durasi_respons_jam", "durasi_selesai_jam", "batas_respons_jam",
        "batas_penyelesaian_jam", "patuh_respons", "patuh_penyelesaian",
        "status_sla"]),
}


def _insert(tabel, kolom):
    return (f"INSERT INTO {tabel} ({', '.join(kolom)}) "
            f"VALUES ({', '.join(':' + k for k in kolom)})")


def muat_staging(conn, data):
    for jenis, baris in data.items():
        tabel = TABEL_STAGING[jenis]
        kolom = ["source_file", "row_num"] + KOLOM[jenis]
        ubah = ", ".join(f"{k} = EXCLUDED.{k}" for k in KOLOM[jenis])
        sql = (f"{_insert(tabel, kolom)} ON CONFLICT (source_file, row_num) "
               f"DO UPDATE SET {ubah}, loaded_at = now()")
        if baris:
            conn.execute(text(sql), baris)
        # Bila berkas bernama sama kini lebih pendek, buang sisa baris lama
        nama_berkas = {r["source_file"] for r in baris}
        for nama in nama_berkas:
            jumlah = max(r["row_num"] for r in baris if r["source_file"] == nama)
            conn.execute(
                text(f"DELETE FROM {tabel} WHERE source_file = :f AND row_num > :n"),
                {"f": nama, "n": jumlah})


def baca_staging(conn):
    return {
        jenis: [dict(r) for r in conn.execute(
            text(f"SELECT * FROM {tabel} ORDER BY stg_id")).mappings().all()]
        for jenis, tabel in TABEL_STAGING.items()
    }


def muat_analytics(conn, hasil):
    # Urutan penting karena foreign key: sla & pesanan dulu
    for nama, (tabel, kunci, kolom) in TABEL_ANALYTICS.items():
        baris = [{k: r[k] for k in kolom} for r in hasil[nama]]
        if not baris:
            continue
        ubah = ", ".join(f"{k} = EXCLUDED.{k}" for k in kolom if k != kunci)
        sql = (f"{_insert(tabel, kolom)} ON CONFLICT ({kunci}) "
               f"DO UPDATE SET {ubah}, updated_at = now()")
        conn.execute(text(sql), baris)

    # Frekuensi kata dihitung ulang penuh setiap run
    conn.execute(text("DELETE FROM analytics.frekuensi_kata"))
    if hasil["frekuensi"]:
        kolom = ["kategori_penilaian", "kata", "frekuensi", "peringkat"]
        conn.execute(text(_insert("analytics.frekuensi_kata", kolom)),
                     hasil["frekuensi"])


def mulai_log(conn, mode):
    return conn.execute(
        text("INSERT INTO analytics.etl_run_log (mode) VALUES (:mode) RETURNING run_id"),
        {"mode": mode}).scalar_one()


def simpan_kualitas(conn, run_id, hasil):
    if hasil["dq"]:
        kolom = ["run_id", "tabel", "dimensi", "aturan", "jumlah_diperiksa",
                 "jumlah_gagal", "persen_lolos"]
        conn.execute(text(_insert("analytics.dq_hasil", kolom)),
                     [{"run_id": run_id, **r} for r in hasil["dq"]])
    if hasil["tolak"]:
        sql = ("INSERT INTO analytics.dq_reject (run_id, tabel, kunci, alasan, data_mentah) "
               "VALUES (:run_id, :tabel, :kunci, :alasan, CAST(:data_mentah AS jsonb))")
        conn.execute(text(sql), [
            {"run_id": run_id, "tabel": r["tabel"], "kunci": r["kunci"],
             "alasan": r["alasan"], "data_mentah": json.dumps(r["data_mentah"])}
            for r in hasil["tolak"]])


def selesai_log(conn, run_id, status, berkas=None, dibaca=0, dimuat=0,
                ditolak=0, pesan=None):
    conn.execute(text("""
        UPDATE analytics.etl_run_log
        SET selesai = clock_timestamp(), status = :status,
            berkas_diproses = :berkas, baris_dibaca = :dibaca,
            baris_dimuat = :dimuat, baris_ditolak = :ditolak, pesan = :pesan
        WHERE run_id = :run_id
    """), {"run_id": run_id, "status": status, "berkas": berkas, "dibaca": dibaca,
           "dimuat": dimuat, "ditolak": ditolak, "pesan": pesan})
