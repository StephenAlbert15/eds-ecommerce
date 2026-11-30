"""
cek_etl.py
Lokasi: eds_project/src/cek_etl.py

Tahap 7: menguji hasil ETL (hanya membaca, tidak mengubah data).
Jalankan setelah etl.py berhasil minimal 2 kali:
    python .\\src\\cek_etl.py
"""
import sys

from sqlalchemy import create_engine, text

import config

# (nama uji, query yang menghasilkan 1 angka, nilai yang diharapkan)
UJI = {
    "1. Jumlah baris": [
        ("staging.stg_pesanan", "SELECT count(*) FROM staging.stg_pesanan", 302),
        ("staging.stg_ulasan", "SELECT count(*) FROM staging.stg_ulasan", 191),
        ("staging.stg_tiket", "SELECT count(*) FROM staging.stg_tiket", 81),
        ("staging.stg_kebijakan_sla", "SELECT count(*) FROM staging.stg_kebijakan_sla", 5),
        ("analytics.dim_kebijakan_sla", "SELECT count(*) FROM analytics.dim_kebijakan_sla", 5),
        ("analytics.pesanan", "SELECT count(*) FROM analytics.pesanan", 295),
        ("analytics.ulasan", "SELECT count(*) FROM analytics.ulasan", 182),
        ("analytics.tiket", "SELECT count(*) FROM analytics.tiket", 79),
        ("kategori yang punya frekuensi kata",
         "SELECT count(DISTINCT kategori_penilaian) FROM analytics.frekuensi_kata", 3),
        ("kategori dengan lebih dari 20 kata", """
            SELECT count(*) FROM (
                SELECT kategori_penilaian FROM analytics.frekuensi_kata
                GROUP BY kategori_penilaian HAVING count(*) > 20
            ) x
         """, 0),
    ],
    "2. Status pesanan": [
        (s, f"SELECT count(*) FROM analytics.pesanan WHERE status_pesanan = '{s}'", n)
        for s, n in (("diterima", 220), ("dikirim", 30),
                     ("diproses", 25), ("dibatalkan", 20))
    ],
    "3. Ketepatan pengiriman dan SLA": [
        ("pesanan tepat waktu",
         "SELECT count(*) FROM analytics.pesanan WHERE status_ketepatan = 'tepat waktu'", 170),
        ("pesanan terlambat",
         "SELECT count(*) FROM analytics.pesanan WHERE status_ketepatan = 'terlambat'", 48),
        ("tiket patuh SLA",
         "SELECT count(*) FROM analytics.tiket WHERE status_sla = 'patuh'", 53),
        ("tiket tidak patuh SLA",
         "SELECT count(*) FROM analytics.tiket WHERE status_sla = 'tidak patuh'", 24),
        ("tiket belum dinilai",
         "SELECT count(*) FROM analytics.tiket WHERE status_sla = 'belum dinilai'", 2),
    ],
    "4. Konsistensi antar tabel (angka = jumlah baris yang salah)": [
        ("total jumlah_ulasan di pesanan",
         "SELECT sum(jumlah_ulasan)::int FROM analytics.pesanan", 182),
        ("total jumlah_tiket di pesanan",
         "SELECT sum(jumlah_tiket)::int FROM analytics.pesanan", 79),
        ("ulasan terbaru salah", """
            SELECT count(*) FROM analytics.pesanan p
            LEFT JOIN (
                SELECT DISTINCT ON (order_id) order_id, review_id, rating
                FROM analytics.ulasan
                ORDER BY order_id, tanggal_ulasan DESC NULLS LAST, review_id DESC
            ) u ON u.order_id = p.order_id
            WHERE p.review_id_terbaru IS DISTINCT FROM u.review_id
               OR p.rating_terbaru IS DISTINCT FROM u.rating
         """, 0),
        ("label ketepatan salah", """
            SELECT count(*) FROM analytics.pesanan
            WHERE status_pesanan = 'diterima'
              AND tanggal_diterima IS NOT NULL AND estimasi_pengiriman IS NOT NULL
              AND status_ketepatan IS DISTINCT FROM
                  CASE WHEN tanggal_diterima::date > estimasi_pengiriman
                       THEN 'terlambat' ELSE 'tepat waktu' END
         """, 0),
        ("kepatuhan respons salah", """
            SELECT count(*) FROM analytics.tiket
            WHERE waktu_respons IS NOT NULL
              AND patuh_respons IS DISTINCT FROM
                  (waktu_respons - waktu_dibuat <= batas_respons_jam * interval '1 hour')
         """, 0),
        ("kepatuhan penyelesaian salah", """
            SELECT count(*) FROM analytics.tiket
            WHERE status_tiket = 'selesai' AND waktu_selesai IS NOT NULL
              AND patuh_penyelesaian IS DISTINCT FROM
                  (waktu_selesai - waktu_dibuat <= batas_penyelesaian_jam * interval '1 hour')
         """, 0),
    ],
}


def main():
    engine = create_engine(config.database_url())
    gagal = 0
    with engine.begin() as conn:
        for judul, daftar in UJI.items():
            print(f"\n=== {judul} ===")
            for nama, sql, harapan in daftar:
                hasil = conn.execute(text(sql)).scalar_one()
                lulus = hasil == harapan
                gagal += not lulus
                tanda = "OK   " if lulus else "GAGAL"
                print(f"  [{tanda}] {nama}: {hasil} (harapan {harapan})")

        print("\n=== 5. Idempotensi (2 run sukses terakhir harus sama) ===")
        run = conn.execute(text("""
            SELECT l.run_id, l.baris_dibaca, l.baris_dimuat, l.baris_ditolak,
                   (SELECT count(*) FROM analytics.dq_reject r
                     WHERE r.run_id = l.run_id) AS tercatat_ditolak
            FROM analytics.etl_run_log l
            WHERE l.status = 'sukses'
            ORDER BY l.run_id DESC LIMIT 2
        """)).mappings().all()
        for r in run:
            print(f"  run_id={r['run_id']}: dibaca={r['baris_dibaca']} "
                  f"dimuat={r['baris_dimuat']} ditolak={r['baris_ditolak']} "
                  f"(di dq_reject: {r['tercatat_ditolak']})")
        if len(run) < 2:
            print("  [GAGAL] baru ada kurang dari 2 run sukses. Jalankan etl.py lagi.")
            gagal += 1
        else:
            angka = [(r["baris_dibaca"], r["baris_dimuat"], r["baris_ditolak"],
                      r["tercatat_ditolak"]) for r in run]
            if angka[0] == angka[1] == (579, 561, 18, 18):
                print("  [OK   ] kedua run menghasilkan angka yang sama")
            else:
                print("  [GAGAL] angka antar run berbeda dari harapan")
                gagal += 1
    engine.dispose()

    if gagal:
        print(f"\nHASIL: TAHAP 7 BELUM LULUS ({gagal} uji gagal)")
        sys.exit(1)
    print("\nHASIL: TAHAP 7 LULUS")


if __name__ == "__main__":
    main()
