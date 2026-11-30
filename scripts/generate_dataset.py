"""
generate_dataset.py
Lokasi: eds_project/scripts/generate_dataset.py

Membuat 4 berkas dataset simulasi e-commerce (100% buatan sendiri):
  - pesanan.csv
  - ulasan.csv
  - tiket_keluhan.json
  - kebijakan_penanganan_keluhan.pdf
Hasil disimpan di eds_project/data/source/

Catatan: reportlab HANYA dipakai di skrip ini untuk membuat PDF contoh.
Pipeline ETL sendiri tetap memakai pdfplumber untuk membaca PDF.
"""
import json
import random
from datetime import datetime, timedelta, time
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

SEED = 42
random.seed(SEED)

BASE_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = BASE_DIR / "data" / "source"
OUT_DIR.mkdir(parents=True, exist_ok=True)

CUTOFF = datetime(2026, 11, 30, 23, 59, 59)  # "hari ini" data simulasi
FMT = "%Y-%m-%d %H:%M:%S"

# Kategori, prioritas, batas respons (jam), batas penyelesaian (jam)
SLA = [
    ("Keterlambatan Pengiriman", "Sedang", 8, 48),
    ("Barang Rusak", "Tinggi", 4, 48),
    ("Barang Tidak Sesuai", "Sedang", 8, 72),
    ("Pengembalian Dana", "Tinggi", 4, 72),
    ("Pertanyaan Layanan", "Rendah", 24, 96),
]
SLA_MAP = {k: (p, r, s) for k, p, r, s in SLA}


def rand_dt(start, end):
    return start + timedelta(seconds=random.randint(0, int((end - start).total_seconds())))


def fmt(d):
    return d.strftime(FMT) if d else None


# ---------------------------------------------------------------- PESANAN
def build_orders():
    statuses = (["diterima"] * 225 + ["dikirim"] * 30 +
                ["diproses"] * 25 + ["dibatalkan"] * 20)
    random.shuffle(statuses)
    rows = []
    for st in statuses:
        o = {"status_pesanan": st, "kirim": None, "terima": None,
             "late": False, "est_date": None}
        if st == "diterima":
            t0 = rand_dt(datetime(2026, 6, 1, 7), datetime(2026, 11, 15, 22))
            kirim = t0 + timedelta(hours=random.randint(4, 30))
            est_date = (t0 + timedelta(days=random.randint(4, 6))).date()
            if random.random() < 0.25:  # terlambat
                terima = datetime.combine(
                    est_date + timedelta(days=random.randint(1, 4)),
                    time(random.randint(9, 20), random.randint(0, 59)))
            else:
                terima = rand_dt(kirim + timedelta(hours=36),
                                 datetime.combine(est_date, time(20, 0)))
            o.update(t0=t0, kirim=kirim, terima=terima, est_date=est_date,
                     late=terima.date() > est_date)
        elif st == "dikirim":
            t0 = rand_dt(datetime(2026, 11, 24, 8), datetime(2026, 11, 28, 12))
            o.update(t0=t0, kirim=t0 + timedelta(hours=random.randint(4, 30)),
                     est_date=(t0 + timedelta(days=random.randint(4, 6))).date())
        elif st == "diproses":
            t0 = rand_dt(datetime(2026, 11, 29, 6), datetime(2026, 11, 30, 20))
            o.update(t0=t0, est_date=(t0 + timedelta(days=random.randint(3, 6))).date())
        else:  # dibatalkan
            t0 = rand_dt(datetime(2026, 6, 1, 7), datetime(2026, 11, 28, 22))
            o.update(t0=t0,
                     est_date=(t0 + timedelta(days=5)).date() if random.random() < 0.5 else None)
        o["total_pembayaran"] = random.randrange(25000, 2500000, 500)
        o["customer_id"] = f"CUST-{random.randint(1, 150):03d}"
        rows.append(o)
    rows.sort(key=lambda x: x["t0"])
    for i, o in enumerate(rows, start=1):
        o["order_id"] = f"ORD-{i:04d}"
    return rows


# ----------------------------------------------------------------- TIKET
def make_times(created, kategori):
    _, resp_lim, res_lim = SLA_MAP[kategori]
    if (CUTOFF - created).days > 14:
        status = "selesai"
    else:
        status = random.choices(["selesai", "diproses", "baru"], [0.7, 0.2, 0.1])[0]
    if status == "baru":
        return "baru", None, None
    resp_h = (resp_lim * random.uniform(0.15, 1.0) if random.random() < 0.85
              else resp_lim * random.uniform(1.1, 2.5))
    respons = created + timedelta(minutes=int(resp_h * 60))
    selesai = None
    if status == "selesai":
        res_h = (res_lim * random.uniform(0.25, 1.0) if random.random() < 0.8
                 else res_lim * random.uniform(1.1, 2.0))
        res_h = max(res_h, resp_h + random.uniform(1, 6))
        selesai = created + timedelta(minutes=int(res_h * 60))
    if respons > CUTOFF:
        return "baru", None, None
    if selesai and selesai > CUTOFF:
        return "diproses", respons, None
    return status, respons, selesai


def build_tickets(orders):
    diterima = [o for o in orders if o["status_pesanan"] == "diterima"]
    dikirim = [o for o in orders if o["status_pesanan"] == "dikirim"]
    late = [o for o in diterima if o["late"]]
    assert len(late) >= 28, "Pesanan terlambat kurang dari 28, ganti SEED"
    others = ["Barang Rusak", "Barang Tidak Sesuai", "Pengembalian Dana", "Pertanyaan Layanan"]

    plan = []  # (order, kategori)
    for o in random.sample(late, 28):
        plan.append((o, "Keterlambatan Pengiriman"))
    for o in random.sample(dikirim, 4):
        plan.append((o, "Pertanyaan Layanan"))
    used = {o["order_id"] for o, _ in plan}
    pool = [o for o in diterima if o["order_id"] not in used]
    for o in random.sample(pool, 42):
        plan.append((o, random.choice(others)))
    # 6 pesanan mendapat tiket kedua (relasi one-to-many)
    cats = {}
    for o, c in plan:
        cats.setdefault(o["order_id"], set()).add(c)
    repeat_pool = [o for o, _ in plan if o["status_pesanan"] == "diterima"]
    for o in random.sample(repeat_pool, 6):
        c = random.choice([x for x in others if x not in cats[o["order_id"]]])
        cats[o["order_id"]].add(c)
        plan.append((o, c))

    tickets = []
    for o, kat in plan:
        if kat == "Keterlambatan Pengiriman":
            created = (datetime.combine(o["est_date"], time(8, 0))
                       + timedelta(minutes=random.randint(0, 20 * 60)))
        elif o["status_pesanan"] == "dikirim":
            created = o["kirim"] + timedelta(hours=random.randint(2, 20))
        else:
            created = o["terima"] + timedelta(minutes=random.randint(60, 72 * 60))
        st, resp, sel = make_times(created, kat)
        tickets.append({"order_id": o["order_id"], "kategori_keluhan": kat,
                        "status_tiket": st, "waktu_dibuat": created,
                        "waktu_respons": resp, "waktu_selesai": sel})
    tickets.sort(key=lambda t: t["waktu_dibuat"])
    for i, t in enumerate(tickets, start=1):
        t["ticket_id"] = f"TKT-{i:04d}"
    return tickets


# ---------------------------------------------------------------- ULASAN
POS = [
    "Barang sampai dengan aman dan sesuai pesanan.",
    "Kualitas produk bagus banget, sesuai deskripsi.",
    "Pengiriman cepat dan kemasan rapi.",
    "Penjual ramah dan respon chat cepat.",
    "Harga murah tapi kualitas oke, recommended.",
    "Packing tebal dan aman, barang tidak rusak sama sekali.",
    "Udah beberapa kali beli disini dan selalu puas.",
    "Produk original, warna sesuai dengan foto.",
    "Barang berfungsi dengan baik, sangat membantu.",
    "Proses pesanan cepat, tidak ada kendala.",
]
NEU = [
    "Barang sesuai tapi pengiriman agak lama.",
    "Kualitas lumayan, harga sepadan.",
    "Kemasan biasa saja, barang masih aman.",
    "Produk oke tapi ada sedikit lecet di bagian samping.",
    "Ukuran kurang pas tapi masih bisa dipakai.",
    "Pelayanan standar, gak ada masalah besar.",
    "Warna agak beda dari foto, tapi tidak masalah.",
    "Barang diterima dengan baik, pengiriman biasa saja.",
]
NEG = [
    "Kemasan rusak dan produk penyok.",
    "Respon penjual lambat banget, chat tidak dibalas.",
    "Barang yang diterima tidak sesuai dengan foto.",
    "Kecewa, kualitas jelek dan belum ada solusi.",
    "Produk cacat, minta tukar tapi belum diproses.",
    "Barang kotor dan kurang layak, nggak akan beli lagi.",
    "Pelayanan buruk, komplain belum ditanggapi.",
]
NEG_LATE = [
    "Barang telat sampai, gak sesuai estimasi.",
    "Pengiriman lama banget, nunggu lebih dari seminggu.",
    "Kurir lambat, paket belum sampai padahal sudah lewat estimasi.",
    "Terlambat parah, tidak ada kabar dari penjual.",
]
CLOSE = {
    "pos": ["Pasti beli lagi.", "Terima kasih penjual.", "Mantap pokoknya.", "Sukses terus ya."],
    "neu": ["Semoga ke depan lebih baik.", "Cukup lah untuk harganya."],
    "neg": ["Tolong diperbaiki pelayanannya.", "Kecewa berat.", "Gak puas sama sekali."],
}
TITLES = {
    "pos": ["Puas banget", "Barang bagus", "Recommended seller", "Mantap", "Sesuai harapan"],
    "neu": ["Lumayan", "Biasa saja", "Cukup baik", "Standar"],
    "neg": ["Kecewa", "Pengiriman lama", "Barang bermasalah", "Tidak puas"],
}


def group_of(r):
    return "pos" if r >= 4 else ("neu" if r == 3 else "neg")


def make_comment(rating, late):
    g = group_of(rating)
    parts = random.sample({"pos": POS, "neu": NEU, "neg": NEG}[g], 2)
    if g == "neg" and late and random.random() < 0.6:
        parts[0] = random.choice(NEG_LATE)
    if random.random() < 0.35:
        parts.append(random.choice(CLOSE[g]))
    text = " ".join(parts)
    if random.random() < 0.2:
        text += f" {rating}/5"
    return text


def pick_rating(late, has_ticket):
    if late and has_ticket:
        w = [40, 30, 15, 10, 5]
    elif late or has_ticket:
        w = [22, 26, 22, 18, 12]
    else:
        w = [2, 4, 12, 36, 46]
    return random.choices([1, 2, 3, 4, 5], w)[0]


def build_reviews(orders, tickets):
    ticket_orders = {t["order_id"] for t in tickets}
    diterima = [o for o in orders if o["status_pesanan"] == "diterima"]
    chosen = random.sample(diterima, 175)
    firsts, seconds = [], []
    for o in chosen:
        hastk = o["order_id"] in ticket_orders
        d1 = rand_dt(o["terima"] + timedelta(hours=1),
                     min(o["terima"] + timedelta(days=7), CUTOFF))
        r = pick_rating(o["late"], hastk)
        firsts.append({"order_id": o["order_id"], "rating": r, "tanggal": d1,
                       "judul_ulasan": random.choice(TITLES[group_of(r)]),
                       "komentar": make_comment(r, o["late"]), "_o": o, "_hastk": hastk})
    # 15 pesanan mendapat ulasan kedua (3 di antaranya waktu sama -> uji tie-break)
    for i, f in enumerate(random.sample(firsts, 15)):
        o = f["_o"]
        d2 = f["tanggal"] if i < 3 else min(f["tanggal"] + timedelta(hours=random.randint(5, 72)), CUTOFF)
        r = pick_rating(o["late"], f["_hastk"])
        seconds.append({"order_id": o["order_id"], "rating": r, "tanggal": d2,
                        "judul_ulasan": random.choice(TITLES[group_of(r)]),
                        "komentar": make_comment(r, o["late"])})
    allr = firsts + seconds
    allr.sort(key=lambda x: x["tanggal"])  # sort stabil: ulasan pertama lebih dulu
    for i, r in enumerate(allr, start=1):
        r["review_id"] = f"REV-{i:04d}"
    return allr


# ------------------------------------------------------------------- PDF
def build_pdf(path):
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm,
                            title="Kebijakan Penanganan Keluhan Pelanggan")
    data = [["Kategori Keluhan", "Prioritas", "Batas Respons (jam)", "Batas Penyelesaian (jam)"]]
    data += [[k, p, str(r), str(s)] for k, p, r, s in SLA]
    table = Table(data, colWidths=[150, 70, 110, 130])
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.8, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story = [
        Paragraph("Kebijakan Penanganan Keluhan Pelanggan", styles["Title"]),
        Paragraph("Dokumen simulasi platform e-commerce (data buatan sendiri) - Versi 1.0", styles["Normal"]),
        Spacer(1, 14),
        Paragraph("1. Tujuan", styles["Heading2"]),
        Paragraph("Dokumen ini menetapkan batas waktu respons dan penyelesaian setiap tiket "
                  "keluhan pelanggan agar penanganan keluhan terukur dan konsisten.", styles["Normal"]),
        Spacer(1, 10),
        Paragraph("2. Tabel Batas Waktu Penanganan (SLA)", styles["Heading2"]),
        table,
        Spacer(1, 10),
        Paragraph("3. Ketentuan Umum", styles["Heading2"]),
        Paragraph("a. Batas waktu dihitung dalam jam sejak tiket dibuat (waktu_dibuat).", styles["Normal"]),
        Paragraph("b. Respons adalah balasan pertama petugas layanan pelanggan kepada pelanggan.", styles["Normal"]),
        Paragraph("c. Penyelesaian adalah saat tiket dinyatakan selesai oleh petugas.", styles["Normal"]),
        Paragraph("d. Tiket yang melewati batas waktu dicatat sebagai tidak patuh SLA.", styles["Normal"]),
    ]
    doc.build(story)


# ------------------------------------------------------------------ MAIN
def main():
    orders = build_orders()
    tickets = build_tickets(orders)
    reviews = build_reviews(orders, tickets)

    # ---- tabel pesanan (bersih)
    pes = []
    for o in orders:
        pes.append({
            "order_id": o["order_id"], "customer_id": o["customer_id"],
            "tanggal_pesanan": fmt(o["t0"]), "status_pesanan": o["status_pesanan"],
            "total_pembayaran": o["total_pembayaran"],
            "tanggal_pengiriman": fmt(o["kirim"]), "tanggal_diterima": fmt(o["terima"]),
            "estimasi_pengiriman": o["est_date"].strftime("%Y-%m-%d") if o["est_date"] else None})

    # ---- sisipkan data tidak sempurna pesanan (<5%)
    rnd = random.Random(SEED + 1)
    idx_terima = [i for i, r in enumerate(pes) if r["status_pesanan"] == "diterima"]
    pick = rnd.sample(idx_terima, 9)
    for i in pick[0:3]:   # konsistensi: diterima < dikirim
        k = datetime.strptime(pes[i]["tanggal_pengiriman"], FMT)
        pes[i]["tanggal_diterima"] = fmt(k - timedelta(days=1))
    for i in pick[3:5]:   # kelengkapan: estimasi kosong padahal wajib
        pes[i]["estimasi_pengiriman"] = None
    pes[pick[5]]["total_pembayaran"] = 0         # validitas
    pes[pick[6]]["total_pembayaran"] = -150000   # validitas
    pes[pick[7]]["status_pesanan"] = " Diterima "  # string tidak seragam
    pes[pick[8]]["status_pesanan"] = "DITERIMA"
    for i in rnd.sample(range(len(pes)), 2):     # keunikan: baris ganda
        pes.append(dict(pes[i]))

    # ---- ulasan
    ulas = [{"review_id": r["review_id"], "order_id": r["order_id"], "rating": r["rating"],
             "judul_ulasan": r["judul_ulasan"], "komentar": r["komentar"],
             "tanggal_ulasan": fmt(r["tanggal"])} for r in reviews]
    pick = rnd.sample(range(len(ulas)), 5)
    ulas[pick[0]]["rating"] = 0                  # validitas
    ulas[pick[1]]["rating"] = 6                  # validitas
    ulas[pick[2]]["komentar"] = None             # kelengkapan
    ulas[pick[3]]["komentar"] = None             # kelengkapan
    ulas[pick[4]]["order_id"] = "ORD-9999"       # konsistensi: order tidak ada
    ulas.append(dict(ulas[rnd.randrange(len(ulas))]))  # keunikan

    # ---- tiket
    tik = [{"ticket_id": t["ticket_id"], "order_id": t["order_id"],
            "kategori_keluhan": t["kategori_keluhan"], "status_tiket": t["status_tiket"],
            "waktu_dibuat": fmt(t["waktu_dibuat"]), "waktu_respons": fmt(t["waktu_respons"]),
            "waktu_selesai": fmt(t["waktu_selesai"])} for t in tickets]
    tik[rnd.randrange(len(tik))]["kategori_keluhan"] = "  barang rusak "  # string kotor
    selesai_idx = [i for i, t in enumerate(tik) if t["waktu_selesai"]]
    j = rnd.choice(selesai_idx)  # konsistensi: selesai < dibuat
    dibuat = datetime.strptime(tik[j]["waktu_dibuat"], FMT)
    tik[j]["waktu_selesai"] = fmt(dibuat - timedelta(hours=2))
    tik.append(dict(tik[rnd.randrange(len(tik))]))  # keunikan

    # ---- tulis berkas
    pd.DataFrame(pes).to_csv(OUT_DIR / "pesanan.csv", index=False, encoding="utf-8")
    pd.DataFrame(ulas).to_csv(OUT_DIR / "ulasan.csv", index=False, encoding="utf-8")
    with open(OUT_DIR / "tiket_keluhan.json", "w", encoding="utf-8") as f:
        json.dump(tik, f, ensure_ascii=False, indent=2)
    build_pdf(OUT_DIR / "kebijakan_penanganan_keluhan.pdf")

    print("Dataset berhasil dibuat di:", OUT_DIR)
    print(f"pesanan.csv      : {len(pes)} baris (300 order unik + 2 duplikat)")
    print(f"ulasan.csv       : {len(ulas)} baris (190 unik + 1 duplikat)")
    print(f"tiket_keluhan    : {len(tik)} record (80 unik + 1 duplikat)")
    print("kebijakan PDF    : 5 kategori SLA")


if __name__ == "__main__":
    main()