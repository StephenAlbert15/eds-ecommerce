"""
nlp.py
Lokasi: eds_project/src/nlp.py

Pemrosesan komentar ulasan dengan NLTK (tanpa machine learning):
case folding -> bersihkan tanda baca/angka -> normalisasi kata tidak baku
-> buang stopwords bahasa Indonesia (kata negasi dipertahankan)
-> hitung 20 kata teratas per kategori penilaian.

Sekali saja, unduh daftar stopwords:
    python -c "import nltk; nltk.download('stopwords')"
"""
import re
from collections import Counter
from functools import lru_cache

from nltk.corpus import stopwords
from nltk.tokenize import wordpunct_tokenize

NORMALISASI = {
    "gak": "tidak", "ga": "tidak", "gk": "tidak", "nggak": "tidak",
    "ngga": "tidak", "enggak": "tidak", "tdk": "tidak",
    "blm": "belum", "krg": "kurang",
    "udah": "sudah", "udh": "sudah", "sdh": "sudah",
    "telat": "terlambat", "nunggu": "menunggu",
    "banget": "sangat", "bgt": "sangat",
    "yg": "yang", "dg": "dengan", "dgn": "dengan",
    "brg": "barang", "disini": "sini",
}

KATA_NEGASI = {"tidak", "belum", "kurang", "bukan", "jangan"}

# Partikel/kata sapaan yang tidak bermakna, pelengkap daftar NLTK
STOPWORDS_TAMBAHAN = {"nya", "lah", "ya", "sini"}


@lru_cache(maxsize=1)
def daftar_stopwords():
    """Stopwords Indonesia dari NLTK, dikurangi kata negasi."""
    try:
        dasar = stopwords.words("indonesian")
    except (LookupError, OSError) as error:
        raise RuntimeError(
            "Stopwords NLTK belum tersedia. Jalankan: "
            "python -c \"import nltk; nltk.download('stopwords')\"") from error
    return frozenset((set(dasar) | STOPWORDS_TAMBAHAN) - KATA_NEGASI)


def bersihkan_komentar(komentar):
    """Kembalikan komentar bersih (string). Kosong bila tidak ada kata."""
    teks = (komentar or "").lower()             # case folding
    teks = re.sub(r"[^a-z\s]", " ", teks)       # buang tanda baca & angka
    kata = [NORMALISASI.get(k, k) for k in wordpunct_tokenize(teks)]
    buang = daftar_stopwords()
    return " ".join(k for k in kata if len(k) > 1 and k not in buang)


def frekuensi_kata(ulasan, jumlah=20):
    """20 kata teratas untuk tiap kategori penilaian."""
    hasil = []
    for kategori in ("positif", "netral", "negatif"):
        hitung = Counter()
        for u in ulasan:
            if u["kategori_penilaian"] == kategori:
                hitung.update((u["komentar_bersih"] or "").split())
        # urutkan: frekuensi terbesar, lalu abjad (agar hasil selalu sama)
        urut = sorted(hitung.items(), key=lambda x: (-x[1], x[0]))[:jumlah]
        for peringkat, (kata, n) in enumerate(urut, start=1):
            hasil.append({
                "kategori_penilaian": kategori, "kata": kata,
                "frekuensi": n, "peringkat": peringkat,
            })
    return hasil
