"""Konfigurasi path, bobot skor, normalisasi typo, dan kamus konsep fungsi."""

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SAMPLE_DIR = ROOT_DIR / "Sampel data" / "v6"
QUERY_FILE = SAMPLE_DIR / "data_yang_dicari.xlsx"
QUERY_SHEET = "Data Paket Produk"
CANDIDATE_FILE = SAMPLE_DIR / "data_yang_didapat.xlsx"
CANDIDATE_SHEETS = [
    "Transaksi Produk Sejenis 2025",
    "Produk Sejenis Jabar < 20250909",
    "TayangProduk Sejenis < 20250909",
]

OUTPUT_DIR = Path(__file__).resolve().parent / "output"

# Bobot hybrid retrieval (total = 1.0)
WEIGHT_FUNCTION = 0.50
WEIGHT_SPEC = 0.30
WEIGHT_BM25 = 0.20

# Top-K pengaturan
RETRIEVAL_TOP_K = 50
FINAL_TOP_K = 10

# Threshold grading MVP
GRADE_DIRECT_MIN = 0.62
GRADE_SIMILAR_MIN = 0.38
GRADE_RELATED_MIN = 0.22

# Normalisasi typo yang sering muncul di data Inaproc
TYPO_MAP = {
    "driyer": "dryer",
    "drayer": "dryer",
    "drier": "dryer",
    "linnya": "lainnya",
    "scrapper": "scraper",
    "scaper": "scraper",
    "stell": "steel",
    "stainles": "stainless",
    "incenerator": "incinerator",
    "insenerator": "incinerator",
    "insineretor": "incinerator",
    "pirolis": "pirolisis",
    "pyrolisis": "pirolisis",
    "pyrolis": "pirolisis",
    "peletizer": "pelletizer",
    "extruderr": "extruder",
    "ekstruder": "extruder",
    "conveyer": "conveyor",
    "konveyor": "conveyor",
    "confeyor": "conveyor",
    "compaktor": "compactor",
    "shreder": "shredder",
    "sreder": "shredder",
    "cruser": "crusher",
    "hoper": "hopper",
    "mixser": "mixer",
    "genzet": "genset",
    "jenzet": "genset",
    "paping": "paving",
    "sperepat": "sparepart",
    "sparepats": "sparepart",
    "sparepar": "sparepart",
    "mantenence": "maintenance",
    "maintenace": "maintenance",
    "maintance": "maintenance",
}

# Stopword ringan untuk Bahasa Indonesia & label katalog
STOPWORDS = {
    "dan", "atau", "yang", "untuk", "dengan", "pada", "dari", "ke", "di", "ini",
    "itu", "adalah", "sebagai", "serta", "dalam", "akan", "bisa", "dapat", "juga",
    "sudah", "belum", "tidak", "ada", "tanpa", "oleh", "kami", "anda", "bapak",
    "ibu", "unit", "pcs", "buah", "set", "paket", "produk", "barang", "spesifikasi",
    "deskripsi", "tersedia", "harga", "tipe", "type", "model", "garansi", "tahun",
    "bulan", "hari", "cm", "mm", "kg", "gr", "gram", "liter", "ltr", "watt", "kw",
    "kapasitas", "dimensi", "berat", "panjang", "lebar", "tinggi", "merk", "brand",
    "mesin", "alat", "lainnya", "ya", "no", "none", "nan", "null", "dan", "the",
    "and", "for", "with", "of", "in", "to", "a", "an",
}

# Kamus konsep fungsi kanonik (Indonesia + istilah teknis Inggris)
# Format: concept_name -> list regex pattern (lowercase)
CONCEPT_PATTERNS = {
    "penghancur_plastik": [
        r"\bpenghancur\b", r"\bpencacah\b", r"\bshredder\b", r"\bcrusher\b",
        r"\bgiling(?:an)?\s+(?:plastik|botol|sampah)\b", r"\bgranulator\b",
        r"\bperajang\s+(?:plastik|botol|sampah)\b",
    ],
    "pemotong_plastik": [
        r"\bpemotong\s+(?:plastik|botol|karet|pipa|kertas|sampah)\b",
        r"\bcutter\b", r"\bslitter\b", r"\bcutting\s+machine\b",
    ],
    "pencuci_plastik": [
        r"\bpencuci\s+(?:plastik|botol|sampah|cacah)\b",
        r"\bwashing\s+line\b", r"\bplastic\s+washer\b", r"\bfriction\s+washer\b",
    ],
    "pengering_pakaian": [
        r"\bpengering\s+(?:baju|pakaian|linen|handuk|laundry|sepatu|helm|karpet)\b",
        r"\balat\s+pengering\s+baju\b", r"\blaundry\b", r"\btumble\s+dryer\b",
        r"\bheat\s*pump\s*dryer\b", r"\bclothes\s+dryer\b", r"\bwasher\s+dryer\b",
        r"\bmesin\s+cuci\s+(?:front|top)\b", r"\b(?:lg|electrolux|maytag|speed\s*queen|diamante|midea|bosch|sharp|samsung|aqua|modena)\b.{0,40}\b(?:pengering|dryer)\b",
        r"\b(?:pengering|dryer)\b.{0,40}\b(?:lg|electrolux|maytag|speed\s*queen|diamante|midea|bosch|sharp|samsung|aqua|modena)\b",
        r"\b(?:pengering|dryer)\b.{0,30}\b(?:baju|pakaian|laundry|linen)\b",
    ],
    "pengering_industri": [
        r"\brotary\s+dryer\b", r"\bpengering\s+(?:plastik|sampah|cacah|pelet|biji|serbuk|kayu|padi|gabah|jagung|kopi|rempah|ikan|pakan|maggot|kompos|cat|kulit|batu\s*bata|ruangan|industri)\b",
        r"\bcentrifugal\s+dryer\b", r"\bdewatering\b", r"\bspin\s+dryer\s+(?:plastik|industri)\b",
        r"\boven\s+pengering\b", r"\bbed\s+dryer\b", r"\bbox\s+dryer\b", r"\bcabinet\s+dryer\b",
        r"\bflash\s+dryer\b", r"\bpemanas\s+ruangan\b", r"\bmesin\s+pengering\b",
    ],
    "peleleh_ekstruder": [
        r"\bextruder\b", r"\bpelletizer\b", r"\bpeleleh\b", r"\bbiji\s+plastik\b",
        r"\bpelet\s+plastik\b", r"\bgranulasi\b", r"\bheating\s+barrel\b",
    ],
    "pirolisis": [
        r"\bpirolisis\b", r"\bpirolisa\b", r"\bpyrolysis\b", r"\breaktor\s+(?:pirolisis|bbm|minyak)\b",
    ],
    "incinerator": [
        r"\bincinerator\b", r"\bpembakar\s+sampah\b", r"\bpencucian\s+asap\b",
        r"\bwet\s+scrubber\b", r"\bscrubber\b", r"\bflue\s+gas\b", r"\bsmokeless\b",
    ],
    "conveyor": [
        r"\bconveyor\b", r"\bbelt\s+conveyor\b", r"\bscrew\s+conveyor\b",
        r"\bscraper\s+conveyor\b", r"\bban\s+berjalan\b", r"\bincline\s+conveyor\b",
    ],
    "hopper": [
        r"\bhopper\b", r"\bcorong\s+(?:umpan|input|masuk|sampah|plastik)\b", r"\bfeeder\b",
    ],
    "ayakan_pemilah": [
        r"\bayakan\b", r"\btrommel\b", r"\bscreen\s+(?:rotary|vibrating|bulat)\b",
        r"\bpemilah(?:an)?\b", r"\bsorting\b", r"\bpengayak\b", r"\bvibrating\s+screen\b",
        r"\bgibrik\b",
    ],
    "penangkap_logam": [
        r"\bpenangkap\s+logam\b", r"\bmagnetic\s+separator\b", r"\bmetal\s+detector\b",
        r"\bpemisah\s+logam\b", r"\bmagnet\s+separator\b", r"\boverband\s+magnet\b",
    ],
    "mixer_pengaduk": [
        r"\bmixer\b", r"\bpengaduk\b", r"\bmolen\b", r"\bribbon\s+mixer\b",
        r"\bpaddle\s+mixer\b", r"\bblending\b",
    ],
    "pencetak_paving": [
        r"\bpaving\s+block\b", r"\bpencetak\s+paving\b", r"\bbatako\b",
        r"\bpress\s+paving\b", r"\bblock\s+machine\b", r"\bcetak\s+bata\b",
    ],
    "panel_kontrol": [
        r"\bpanel\s+(?:mesin|system|sistem|kontrol|control|listrik|daya|power|mdp|sdp|plc|distribusi|ats|amf)\b",
        r"\bcontrol\s+panel\b", r"\bplc\b", r"\binverter\s+panel\b",
    ],
    "genset": [
        r"\bgenset\b", r"\bgenerator\s+set\b", r"\bgenerator\b", r"\b\d+\s*kva\b",
    ],
    "platform_tangga": [
        r"\bplatform\b", r"\bstairway\b", r"\btangga\s+(?:besi|baja|akses|mesin|servis|platform)\b",
        r"\bcatwalk\b", r"\bmezzanine\b", r"\bbordes\b",
    ],
    "mesin_kantong_plastik": [
        r"\bkantong\s+plastik\b", r"\bbag\s+making\b", r"\bblowing\s+film\b",
        r"\bsealing\s+(?:plastik|kantong)\b", r"\bheat\s+seal\b",
    ],
}

# Konsep yang bersifat domain/material untuk penyesuaian skor fungsi
MATERIAL_PATTERNS = {
    "plastik": [r"\bplastik\b", r"\bbotol\b", r"\bpet\b", r"\bpp\b", r"\bhdpe\b", r"\bldpe\b", r"\bpvc\b", r"\bplastic\b"],
    "sampah": [r"\bsampah\b", r"\blimbah\b", r"\bwaste\b", r"\bdomestik\b", r"\borganik\b", r"\banorganik\b", r"\brdf\b", r"\benergi\b", r"\benergy\b"],
    "logam": [r"\blogam\b", r"\bbesi\b", r"\bmetal\b", r"\bmagnet\b"],
    "beton_paving": [r"\bpaving\b", r"\bbatako\b", r"\bbeton\b", r"\bsemen\b", r"\bcor\b", r"\bpasir\b"],
    "pakan_pertanian": [r"\bpadi\b", r"\bgabah\b", r"\bjagung\b", r"\bkopi\b", r"\brempah\b", r"\bpertanian\b", r"\bperkebunan\b", r"\bikan\b", r"\bpakan\b", r"\bpupuk\b", r"\bkompos\b", r"\bcabai\b", r"\bjahe\b", r"\bkunyit\b"],
    "pakaian_laundry": [r"\bbaju\b", r"\bpakaian\b", r"\blaundry\b", r"\blinen\b", r"\bhanduk\b", r"\bkain\b"],
    "cat_kulit": [r"\bcat\b", r"\bpernis\b", r"\bkulit\s+hewan\b", r"\bkayu\b"],
    "ac_hvac": [r"\bvrf\b", r"\bdx\s+system\b", r"\bpanel\s+power\s+ac\b", r"\bhvac\b", r"\bchiller\b"],
}

# Konsep saling bertolak belakang (untuk soft penalty jika beda domain jelas)
CONFLICTING_CONCEPTS = {
    "pengering_industri": {"pengering_pakaian"},
    "pengering_pakaian": {"pengering_industri"},
}

# Boilerplate promosi marketplace yang harus dibuang dari deskripsi/spesifikasi
BOILERPLATE_PATTERNS = [
    r"ketentuan\s+pemesanan.*?(?=(?:informasi\s+produk|spesifikasi|model|kapasitas|dimensi|daya|bahan\s+bakar|$))",
    r"harga\s+belum\s+termasuk\s+ongkir[^\n]*",
    r"pengiriman\s+melalui\s+marketplace\s+dokumen\s+saja[^\n]*",
    r"informasi\s+ongkir\s+silahkan\s+chat\s+admin[^\n]*",
    r"melayani\s+pengiriman\s+seluruh\s+indonesia[^\n]*",
    r"free\s+packing\s+kayu[^\n]*",
    r"free\s+voucher\s+cashback[^\n]*",
    r"free\s+konsultasi\s+online[^\n]*",
    r"karena\s+mesin\s+kami\s+memiliki\s+dimensi\s+yang\s+besar[^\n]*",
    r"sertifikat\s+alat\s+telekomunikasi.*?tidak\s+memiliki[^\n]*",
    r"struktur\s+harga\s*:\s*(?:tidak\s+)?tersedia[^\n]*",
    r"chat\s+admin[^\n]*",
    r"silahkan\s+(?:hubungi|chat|order)[^\n]*",
    r"barang\s+ready\s+stok\s+sebelum\s+terjual[^\n]*",
    r"jika\s+stok\s+habis,\s*inden[^\n]*",
]
