#!/usr/bin/env python3
"""
Merapikan data hasil scraping Formasi CPNS Kemenkes (kebutuhan_teknis_all.csv):
- Memisahkan JABATAN menjadi JENJANG JABATAN dan SPESIALISASI / RINCIAN JABATAN
- Merapikan KUALIFIKASI PENDIDIKAN (delimiter '|' -> '; ')
- Memisahkan SATUAN KERJA (delimiter '|') menjadi hierarki unit & nama fasyankes bersih
- Menambahkan kolom KAB/KOTA dan PROVINSI berdasarkan referensi resmi 514 Kab/Kota & 38 Provinsi Indonesia
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
import urllib.request

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
WILAYAH_JSON = DATA_DIR / "wilayah_kabkota.json"
RS_REF_CSV = DATA_DIR / "rumah_sakit_ref.csv"
RS_REF_URL = "https://raw.githubusercontent.com/zakiego/data-pusdatin-kemenkes/main/rumah_sakit.csv"

# Alias ejaan Kab/Kota (lama / singkatan / typo sumber) -> nama baku di wilayah_kabkota.json
KABKOTA_ALIASES: dict[str, str] = {
    "KAB. PAHUWATO": "KAB. POHUWATO",
    "KAB. PANGKAJENE KEPULAUAN": "KAB. PANGKAJENE DAN KEPULAUAN",
    "KAB. TOBA SAMOSIR": "KAB. TOBA",
    "KOTA PADANG SIDEMPUAN": "KOTA PADANGSIDIMPUAN",
    "KAB. SITARO": "KAB. KEPULAUAN SIAU TAGULANDANG BIARO",
    "KAB. KEP. SITARO": "KAB. KEPULAUAN SIAU TAGULANDANG BIARO",
    "KAB. MEMBERAMO TENGAH": "KAB. MAMBERAMO TENGAH",
    "KAB. TOLI TOLI": "KAB. TOLITOLI",
    "KAB. TOLI-TOLI": "KAB. TOLITOLI",
    "KAB. LABUHAN BATU": "KAB. LABUHANBATU",
    "KAB. LABUHAN BATU SELATAN": "KAB. LABUHANBATU SELATAN",
    "KAB. LABUHAN BATU UTARA": "KAB. LABUHANBATU UTARA",
    "KAB. BANYU ASIN": "KAB. BANYUASIN",
    "KAB. PANGKEP": "KAB. PANGKAJENE DAN KEPULAUAN",
    "KAB. SIDRAP": "KAB. SIDENRENG RAPPANG",
    "KAB. MAHULU": "KAB. MAHAKAM ULU",
    "KAB. TANJUNG JABUNG BARAT": "KAB. TANJUNG JABUNG BARAT",
    "KAB. TANJUNG JABUNG TIMUR": "KAB. TANJUNG JABUNG TIMUR",
    "KOTA JAKARTA PUSAT": "KOTA ADMINISTRASI JAKARTA PUSAT",
    "KOTA JAKARTA UTARA": "KOTA ADMINISTRASI JAKARTA UTARA",
    "KOTA JAKARTA BARAT": "KOTA ADMINISTRASI JAKARTA BARAT",
    "KOTA JAKARTA SELATAN": "KOTA ADMINISTRASI JAKARTA SELATAN",
    "KOTA JAKARTA TIMUR": "KOTA ADMINISTRASI JAKARTA TIMUR",
    "KAB. KEPULAUAN SERIBU": "KAB. ADMINISTRASI KEPULAUAN SERIBU",
    "KAB. MUKO MUKO": "KAB. MUKOMUKO",
    "KAB. MUKO-MUKO": "KAB. MUKOMUKO",
    "KAB. KARANG ASEM": "KAB. KARANGASEM",
    "KAB. BANJAR NEGARA": "KAB. BANJARNEGARA",
    "KAB. PEKALONGAN": "KAB. PEKALONGAN",
    "KAB. KEPULAUAN MENTAWAI": "KAB. KEPULAUAN MENTAWAI",
    "KAB. KEPULAUAN SELAYAR": "KAB. KEPULAUAN SELAYAR",
    "KAB. SELAYAR": "KAB. KEPULAUAN SELAYAR",
    "KAB. PASANGKAYU": "KAB. PASANGKAYU",
    "KAB. MAMUJU UTARA": "KAB. PASANGKAYU",
    "KAB. LIMAPULUH KOTA": "KAB. LIMA PULUH KOTA",
    "KAB. KOTA BARU": "KAB. KOTABARU",
    "KAB. BOLAANG MONGONDOW": "KAB. BOLAANG MONGONDOW",
    "KAB. TIMOR TENGAH SELATAN": "KAB. TIMOR TENGAH SELATAN",
    "KAB. TIMOR TENGAH UTARA": "KAB. TIMOR TENGAH UTARA",
    "KAB. KEPULAUAN SANGIHE": "KAB. KEPULAUAN SANGIHE",
    "KAB. KEPULAUAN TALAUD": "KAB. KEPULAUAN TALAUD",
    "KAB. SIAU TAGULANDANG BIARO": "KAB. KEPULAUAN SIAU TAGULANDANG BIARO",
    "KAB. FAK FAK": "KAB. FAKFAK",
    "KAB. FAK-FAK": "KAB. FAKFAK",
    "KAB. PANGKAL PINANG": "KOTA PANGKAL PINANG",
    "KOTA PANGKALPINANG": "KOTA PANGKAL PINANG",
    "KOTA TANJUNGPINANG": "KOTA TANJUNG PINANG",
    "KOTA TANJUNGBALAI": "KOTA TANJUNG BALAI",
    "KOTA LUBUKLINGGAU": "KOTA LUBUK LINGGAU",
    "KOTA PRABUMULIH": "KOTA PRABUMULIH",
    "KOTA PAGARALAM": "KOTA PAGAR ALAM",
    "KOTA SAWAHLUNTO": "KOTA SAWAHLUNTO",
    "KOTA BUKITTINGGI": "KOTA BUKITTINGGI",
    "KOTA PAREPARE": "KOTA PARE PARE",
    "KOTA PARE PARE": "KOTA PAREPARE",
    "KOTA BAUBAU": "KOTA BAU BAU",
    "KOTA BAU BAU": "KOTA BAUBAU",
    "KOTA PALANGKARAYA": "KOTA PALANGKA RAYA",
    "KOTA BANJARBARU": "KOTA BANJARBARU",
    "KOTA KOTAMOBAGU": "KOTA KOTAMOBAGU",
    "KOTA GUNUNGSITOLI": "KOTA GUNUNGSITOLI",
    "KOTA SUBULUSSALAM": "KOTA SUBULUSSALAM",
    "KOTA LHOKSEUMAWE": "KOTA LHOKSEUMAWE",
    "KOTA SUNGAI PENUH": "KOTA SUNGAI PENUH",
    "KOTA TIDORE KEPULAUAN": "KOTA TIDORE KEPULAUAN",
    "KOTA PEMATANGSIANTAR": "KOTA PEMATANGSIANTAR",
    "KOTA PEMATANG SIANTAR": "KOTA PEMATANGSIANTAR",
}

# Pemetaan pasti 42 RSUP / RS Vertikal Kemenkes -> Kab/Kota baku
RSUP_KABKOTA: dict[str, str] = {
    "RUMAH SAKIT UMUM PUSAT SURABAYA": "KOTA SURABAYA",
    "RUMAH SAKIT UMUM PUSAT MAKASSAR": "KOTA MAKASSAR",
    "RUMAH SAKIT UMUM PUSAT PROF. DR. R.D. KANDOU MANADO": "KOTA MANADO",
    "RUMAH SAKIT UMUM PUSAT DR. SARDJITO YOGYAKARTA": "KAB. SLEMAN",
    "RUMAH SAKIT UMUM PUSAT DR. BEN MBOI KUPANG": "KOTA KUPANG",
    "RUMAH SAKIT UMUM PUSAT FATMAWATI JAKARTA": "KOTA ADMINISTRASI JAKARTA SELATAN",
    "RUMAH SAKIT UMUM PUSAT NASIONAL DR. CIPTO MANGUNKUSUMO JAKARTA": "KOTA ADMINISTRASI JAKARTA PUSAT",
    "RUMAH SAKIT KANKER DHARMAIS JAKARTA": "KOTA ADMINISTRASI JAKARTA BARAT",
    "DIREKTORAT MEDIK DAN KEPERAWATAN-RS KANKER DHARMAIS": "KOTA ADMINISTRASI JAKARTA BARAT",
    "RUMAH SAKIT UMUM PUSAT JAYAPURA": "KOTA JAYAPURA",
    "RUMAH SAKIT UMUM PUSAT PROF. DR. I. G. N. G NGOERAH DENPASAR": "KOTA DENPASAR",
    "RUMAH SAKIT UMUM PUSAT DR. KARIADI SEMARANG": "KOTA SEMARANG",
    "RUMAH SAKIT UMUM PUSAT DR. MOHAMMAD HOESIN PALEMBANG": "KOTA PALEMBANG",
    "RUMAH SAKIT UMUM PUSAT PERSAHABATAN JAKARTA": "KOTA ADMINISTRASI JAKARTA TIMUR",
    "RUMAH SAKIT UMUM PUSAT DR. HASAN SADIKIN BANDUNG": "KOTA BANDUNG",
    "RUMAH SAKIT UMUM PUSAT DR. SITANALA TANGERANG": "KOTA TANGERANG",
    "RUMAH SAKIT UMUM PUSAT DR. M. DJAMIL PADANG": "KOTA PADANG",
    "RUMAH SAKIT ANAK DAN BUNDA HARAPAN KITA JAKARTA": "KOTA ADMINISTRASI JAKARTA BARAT",
    "RUMAH SAKIT UMUM PUSAT H. ADAM MALIK MEDAN": "KOTA MEDAN",
    "RUMAH SAKIT UMUM PUSAT SURAKARTA": "KOTA SURAKARTA",
    "RUMAH SAKIT UMUM PUSAT DR. SOERADJI TIRTONEGORO KLATEN": "KAB. KLATEN",
    "RUMAH SAKIT PARU DR. ARIO WIRAWAN SALATIGA": "KOTA SALATIGA",
    "RUMAH SAKIT ORTOPEDI PROF. DR. R. SOEHARSO SURAKARTA": "KAB. SUKOHARJO",
    "RUMAH SAKIT OTAK DR. DRS. M. HATTA BUKITTINGGI": "KOTA BUKITTINGGI",
    "RUMAH SAKIT PARU DR. GOENAWAN PARTOWIDIGDO CISARUA BOGOR": "KAB. BOGOR",
    "RUMAH SAKIT UMUM PUSAT DR. JOHANNES LEIMENA AMBON": "KOTA AMBON",
    "RUMAH SAKIT PUSAT OTAK NASIONAL PROF. DR. DR. MAHAR MARDJONO JAKARTA": "KOTA ADMINISTRASI JAKARTA TIMUR",
    "RUMAH SAKIT UMUM PUSAT DR. WAHIDIN SUDIROHUSODO MAKASSAR": "KOTA MAKASSAR",
    "RUMAH SAKIT JIWA PROF. DR. SOEROJO MAGELANG": "KOTA MAGELANG",
    "RUMAH SAKIT JANTUNG DAN PEMBULUH DARAH HARAPAN KITA JAKARTA": "KOTA ADMINISTRASI JAKARTA BARAT",
    "RUMAH SAKIT MATA MAKASSAR": "KOTA MAKASSAR",
    "RUMAH SAKIT UMUM PUSAT IBU KOTA NUSANTARA": "KAB. PENAJAM PASER UTARA",
    "RUMAH SAKIT JIWA DR. SOEHARTO HEERDJAN JAKARTA": "KOTA ADMINISTRASI JAKARTA BARAT",
    "RUMAH SAKIT JIWA DR. RADJIMAN WEDIODININGRAT LAWANG": "KAB. MALANG",
    "RUMAH SAKIT JIWA DR. H. MARZOEKI MAHDI BOGOR": "KOTA BOGOR",
    "RUMAH SAKIT PARU DR. H.A. ROTINSULU BANDUNG": "KOTA BANDUNG",
    "RUMAH SAKIT UMUM PUSAT DR. TADJUDDIN CHALID MAKASSAR": "KOTA MAKASSAR",
    "RUMAH SAKIT PENYAKIT INFEKSI PROF. DR. SULIANTI SAROSO JAKARTA": "KOTA ADMINISTRASI JAKARTA UTARA",
    "RUMAH SAKIT UMUM PUSAT DR. RIVAI ABDULLAH BANYUASIN": "KAB. BANYUASIN",
    "RUMAH SAKIT KETERGANTUNGAN OBAT JAKARTA": "KOTA ADMINISTRASI JAKARTA TIMUR",
    "RUMAH SAKIT MATA CICENDO BANDUNG": "KOTA BANDUNG",
    "RUMAH SAKIT UMUM PUSAT RATATOTOK BUYAT": "KAB. MINAHASA TENGGARA",
    "RUMAH SAKIT UMUM PUSAT PEKANBARU": "KOTA PEKANBARU",
}

# Pemetaan pasti RSUD / RS Daerah yang tidak memuat nama Kab/Kota atau ambigu di referensi Pusdatin
RSUD_EXACT_KABKOTA: dict[str, str] = {
    "DIREKTORAT MEDIK DAN KEPERAWATAN-RS KANKER DHARMAIS": "KOTA ADMINISTRASI JAKARTA BARAT",
    "RS BAHTERAMAS PROVINSI SULTRA": "KOTA KENDARI",
    "RS GERBANG SEHAT MAHULU": "KAB. MAHAKAM ULU",
    "RS KELAS D PRATAMA TANALI": "KAB. ENDE",
    "RS MANDALIKA PROVINSI NUSA TENGGARA BARAT": "KAB. LOMBOK TENGAH",
    "RS PRATAMA LOLOGOLU SOGUNA BA ZATO": "KAB. NIAS BARAT",
    "RS PRATAMA MAYAPURIA": "KAB. MOROWALI UTARA",
    "RS PRATAMA WATUNGGONG": "KAB. MANGGARAI TIMUR",
    "RS PRATAMA YOSMAR": "KAB. PEGUNUNGAN ARFAK",
    "RS UMUM DAERAH ABUYA KANGEAN": "KAB. SUMENEP",
    "RS UMUM DAERAH AHMAD SYAFI'I MA'ARIF": "KAB. SIJUNJUNG",
    "RS UMUM DAERAH AJI MUHAMMAD SALEHUDDIN II": "KOTA SAMARINDA",
    "RS UMUM DAERAH ANUGERAH SEHAT AFIAT": "KOTA DEPOK",
    "RS UMUM DAERAH ARJAWINANGUN": "KAB. CIREBON",
    "RS UMUM DAERAH ASIH HUSADA LANGENSARI": "KOTA BANJAR",
    "RS UMUM DAERAH BADAU": "KAB. KAPUAS HULU",
    "RS UMUM DAERAH BANDUNG KIWARI": "KOTA BANDUNG",
    "RS UMUM DAERAH BANGUN PURBA": "KAB. DELI SERDANG",
    "RS UMUM DAERAH BANTARANGIN": "KAB. PONOROGO",
    "RS UMUM DAERAH BATILING": "KAB. PANGKAJENE DAN KEPULAUAN",
    "RS UMUM DAERAH BEDAS ARJASARI": "KAB. BANDUNG",
    "RS UMUM DAERAH BEDAS CIMAUNG": "KAB. BANDUNG",
    "RS UMUM DAERAH BEDAS KERTASARI": "KAB. BANDUNG",
    "RS UMUM DAERAH BEDAS PACIRA": "KAB. BANDUNG",
    "RS UMUM DAERAH BEDAS TEGALLUAR": "KAB. BANDUNG",
    "RS UMUM DAERAH BELIMBING": "KAB. MELAWI",
    "RS UMUM DAERAH BINTAUNA": "KAB. BOLAANG MONGONDOW UTARA",
    "RS UMUM DAERAH BORONG": "KAB. MANGGARAI TIMUR",
    "RS UMUM DAERAH BUDI RAHAYU": "KOTA MAGELANG",
    "RS UMUM DAERAH BUKIT MENOREH": "KAB. MAGELANG",
    "RS UMUM DAERAH CAMPURDARAT": "KAB. TULUNGAGUNG",
    "RS UMUM DAERAH CANDI UMBUL": "KAB. MAGELANG",
    "RS UMUM DAERAH CIKALONGWETAN": "KAB. BANDUNG BARAT",
    "RS UMUM DAERAH CILOGRANG": "KAB. LEBAK",
    "RS UMUM DAERAH DATU KANDANG HAJI": "KAB. BALANGAN",
    "RS UMUM DAERAH DR. ACHMAD DIPONEGORO PUTUSSIBAU": "KAB. KAPUAS HULU",
    "RS UMUM DAERAH DR. ALBERTH H. TOREY": "KAB. TELUK WONDAMA",
    "RS UMUM DAERAH DR. GONDO SUWARNO": "KAB. SEMARANG",
    "RS UMUM DAERAH DR. GUNAWAN MANGUNKUSUMO": "KAB. SEMARANG",
    "RS UMUM DAERAH DR. H. SOEMARNO SOSROAATMOJO": "KAB. KAPUAS",
    "RS UMUM DAERAH DR. HENDRIKUS FERNANDEZ LARANTUKA": "KAB. FLORES TIMUR",
    "RS UMUM DAERAH DR. LA PALALOI": "KAB. MAROS",
    "RS UMUM DAERAH DR. MUCHTAR HASBI": "KAB. ACEH UTARA",
    "RS UMUM DAERAH DR. REHATTA PROVINSI JAWA TENGAH": "KAB. JEPARA",
    "RS UMUM DAERAH DR. SALIM ALKATIRI": "KAB. BURU SELATAN",
    "RS UMUM DAERAH DR. SAM RATULANGI TONDANO": "KAB. MINAHASA",
    "RS UMUM DAERAH DR.H SOEMARNO SOSROATMODJO": "KAB. BULUNGAN",
    "RS UMUM DAERAH DR.H. JUSUF SK": "KOTA TARAKAN",
    "RS UMUM DAERAH DRG. CLARA GOBEL": "KAB. BOALEMO",
    "RS UMUM DAERAH DRS. H. AMRI TAMBUNAN": "KAB. DELI SERDANG",
    "RS UMUM DAERAH EKA CANDRARINI": "KOTA SURABAYA",
    "RS UMUM DAERAH ER DABI": "KAB. YALIMO",
    "RS UMUM DAERAH GEMA SANTI NUSA PENIDA": "KAB. KLUNGKUNG",
    "RS UMUM DAERAH GENENG": "KAB. NGAWI",
    "RS UMUM DAERAH H. OK ARYA ZULKARNAIN": "KAB. BATU BARA",
    "RS UMUM DAERAH IBU FATMAWATI SOEKARNO": "KOTA SURAKARTA",
    "RS UMUM DAERAH ILAGA": "KAB. PUNCAK",
    "RS UMUM DAERAH JUNJUNG BESAOH": "KAB. BANGKA SELATAN",
    "RS UMUM DAERAH KALIDERES": "KOTA ADMINISTRASI JAKARTA BARAT",
    "RS UMUM DAERAH KARANGKEMBANG": "KAB. LAMONGAN",
    "RS UMUM DAERAH KAWALI": "KAB. CIAMIS",
    "RS UMUM DAERAH KELAS D PRATAMA BULU PACCING BIKERU": "KAB. SINJAI",
    "RS UMUM DAERAH KEPOHBARU": "KAB. BOJONEGORO",
    "RS UMUM DAERAH KERANG": "KAB. PASER",
    "RS UMUM DAERAH KESESI PEKALONGAN": "KAB. PEKALONGAN",
    "RS UMUM DAERAH KI AGENG BRONDONG": "KAB. LAMONGAN",
    "RS UMUM DAERAH KI AGENG GETAS PENDOWO GUBUG": "KAB. GROBOGAN",
    "RS UMUM DAERAH KI AGENG SELO": "KAB. GROBOGAN",
    "RS UMUM DAERAH KOLONODALE": "KAB. MOROWALI UTARA",
    "RS UMUM DAERAH LA MAPPAPENNING": "KAB. BONE",
    "RS UMUM DAERAH LA PATARAI": "KAB. BARRU",
    "RS UMUM DAERAH LABUAN": "KAB. PANDEGLANG",
    "RS UMUM DAERAH LAPANGAN SAWANG KAB. SITARO": "KAB. KEPULAUAN SIAU TAGULANDANG BIARO",
    "RS UMUM DAERAH LUKAS ENEMBE KAB. MEMBERAMO TENGAH": "KAB. MAMBERAMO TENGAH",
    "RS UMUM DAERAH LUWUK": "KAB. BANGGAI",
    "RS UMUM DAERAH MALANGBONG": "KAB. GARUT",
    "RS UMUM DAERAH MANGKU JAYA LINGGANG": "KAB. KUTAI BARAT",
    "RS UMUM DAERAH MANTINGAN": "KAB. NGAWI",
    "RS UMUM DAERAH MERAH PUTIH": "KAB. MAGELANG",
    "RS UMUM DAERAH MIJEN": "KOTA SEMARANG",
    "RS UMUM DAERAH MINAS": "KAB. SIAK",
    "RS UMUM DAERAH MITRA SEHAT": "KAB. MINAHASA TENGGARA",
    "RS UMUM DAERAH MUARA BENGKAL": "KAB. KUTAI TIMUR",
    "RS UMUM DAERAH MUHAMMAD ZEIN": "KAB. BELITUNG TIMUR",
    "RS UMUM DAERAH NGANTANG": "KAB. MALANG",
    "RS UMUM DAERAH ODSK": "KOTA MANADO",
    "RS UMUM DAERAH OTO ISKANDAR DI NATA": "KAB. BANDUNG",
    "RS UMUM DAERAH PANGGUL": "KAB. TRENGGALEK",
    "RS UMUM DAERAH PANTI NUGROHO": "KAB. PURBALINGGA",
    "RS UMUM DAERAH PATUH KARYA": "KAB. LOMBOK TIMUR",
    "RS UMUM DAERAH PERPETUA J. SAFANPO": "KAB. ASMAT",
    "RS UMUM DAERAH PONDOK AREN": "KOTA TANGERANG SELATAN",
    "RS UMUM DAERAH PONDOKGEDE": "KOTA BEKASI",
    "RS UMUM DAERAH PROF DR. MARGONO SOEKARJO": "KAB. BANYUMAS",
    "RS UMUM DAERAH PROVINSI PAPUA BARAT": "KAB. MANOKWARI",
    "RS UMUM DAERAH R.A.A TJOKRONEGORO": "KAB. PURWOREJO",
    "RS UMUM DAERAH RAMELA MUARA TAMI": "KOTA JAYAPURA",
    "RS UMUM DAERAH REDA BOLO": "KAB. SUMBA BARAT DAYA",
    "RS UMUM DAERAH RENGASDENGKLOK": "KAB. KARAWANG",
    "RS UMUM DAERAH RH. SATIBI": "KAB. BOGOR",
    "RS UMUM DAERAH RUMBIA": "KAB. BOMBANA",
    "RS UMUM DAERAH SAGARANTEN": "KAB. SUKABUMI",
    "RS UMUM DAERAH SALAK": "KAB. PAKPAK BHARAT",
    "RS UMUM DAERAH SAMIN SUROSENTIKO RANDUBLATUNG": "KAB. BLORA",
    "RS UMUM DAERAH SAPTOSARI": "KAB. GUNUNGKIDUL",
    "RS UMUM DAERAH SARAS ADYATMA": "KAB. BANTUL",
    "RS UMUM DAERAH SENGAYAM": "KAB. KOTABARU",
    "RS UMUM DAERAH SINDANGBARANG": "KAB. CIANJUR",
    "RS UMUM DAERAH SINGASANA": "KAB. TABANAN",
    "RS UMUM DAERAH SITI FATIMAH PROVINSI SUMATERA SELA": "KOTA PALEMBANG",
    "RS UMUM DAERAH SUKAJADI": "KAB. BANYUASIN",
    "RS UMUM DAERAH SUKOWATI TANGEN": "KAB. SRAGEN",
    "RS UMUM DAERAH SULTAN ABDUL AZIZ SYAH PEUREULAK": "KAB. ACEH TIMUR",
    "RS UMUM DAERAH SUMBERGLAGAH": "KAB. MOJOKERTO",
    "RS UMUM DAERAH TAFAERI": "KAB. NIAS UTARA",
    "RS UMUM DAERAH TALAGA": "KAB. MAJALENGKA",
    "RS UMUM DAERAH TELUK KERAMAT": "KAB. SAMBAS",
    "RS UMUM DAERAH TELUK PUCUNG": "KOTA BEKASI",
    "RS UMUM DAERAH TIGARAKSA": "KAB. TANGERANG",
    "RS UMUM DAERAH TIPE D TANJUNG TEBAT": "KAB. LAHAT",
    "RS UMUM DAERAH TUALANG": "KAB. SIAK",
    "RS UMUM DAERAH TUAN BESAR SYARIF IDRUS": "KAB. KUBU RAYA",
    "RS UMUM DAERAH TUAN RONDAHAIM": "KAB. SIMALUNGUN",
    "RS UMUM DAERAH TUANKU IMAM BONJOL": "KAB. PASAMAN",
    "RS UMUM DAERAH TUANKU RAO": "KAB. PASAMAN",
    "RS UMUM DAERAH UMAR MAS'UD BAWEAN": "KAB. GRESIK",
    "RS UMUM DAERAH UMAR WIRAHADIKUSUMAH": "KAB. SUMEDANG",
    "RS UMUM DAERAH WONOMULYO": "KAB. POLEWALI MANDAR",
    "RS UMUM ELIA WARAN": "KAB. MANOKWARI SELATAN",
    "RS UMUM HOBA KALLA": "KAB. SUMBA BARAT",
    "RS UMUM KELAS D PRATAMA MOLA": "KAB. ALOR",
    "RSUD BENDA": "KOTA TANGERANG",
    "RSUD DUA PITUE": "KAB. SIDENRENG RAPPANG",
    "RSUD H. ANDI MAKKARODDA": "KAB. BULUKUMBA",
    "RSUD KELAS D PRATAMA KEI BESAR": "KAB. MALUKU TENGGARA",
    "RSUD SITI FATIMAH": "KOTA PALEMBANG",
    "RSUD TANI DAN NELAYAN TASIKMALAYA": "KAB. TASIKMALAYA",
    "RS UMUM DAERAH KAWERA": "KAB. MAMBERAMO RAYA",
    "RS UMUM DAERAH PRATAMA WAGHETE": "KAB. DEIYAI",
    "RS WAA BANTI": "KAB. MIMIKA",
    "RSUD DR. P. P. MAGRETTI SAUMLAKI": "KAB. KEPULAUAN TANIMBAR",
    "RUMAH SAKIT PRATAMA PONU": "KAB. TIMOR TENGAH UTARA",
}


def norm_kab_key(s: str) -> str:
    s = s.upper().strip()
    s = re.sub(r"^KABUPATEN\s+", "KAB. ", s)
    s = re.sub(r"^KAB\.\s*", "KAB. ", s)
    s = re.sub(r"^KOTA\s+ADM\.\s*", "KOTA ADMINISTRASI ", s)
    s = re.sub(r"^KAB\.\s+ADM\.\s*", "KAB. ADMINISTRASI ", s)
    s = re.sub(r"\bKEP\.\s*", "KEPULAUAN ", s)
    s = re.sub(r"\s+", " ", s)
    return KABKOTA_ALIASES.get(s, s)


def compact_key(s: str) -> str:
    return re.sub(r"[\s\-\.]+", "", s.upper())


def core_rs(name: str) -> str:
    s = name.upper().strip()
    s = re.sub(
        r"^(RUMAH\s+SAKIT|RS)\s+(UMUM\s+DAERAH|UMUM|DAERAH|KHUSUS|KELAS\s+D\s+PRATAMA|KELAS\s+D|PRATAMA|BERGERAK|JIWA|PARU|MATA|KANKER|JANTUNG)\s+",
        "",
        s,
    )
    s = re.sub(r"^(RSUD|RSUP|RSU|RSD|RSJ|RSP|RSK|RS)\s+", "", s)
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


class WilayahResolver:
    def __init__(self) -> None:
        if not WILAYAH_JSON.exists():
            raise FileNotFoundError(f"Referensi wilayah tidak ditemukan: {WILAYAH_JSON}")
        self.wilayah = json.loads(WILAYAH_JSON.read_text(encoding="utf-8"))

        self.by_key: dict[str, dict] = {}
        self.by_compact: dict[str, dict] = {}
        bare_counts: dict[str, int] = {}
        bare_map: dict[str, dict] = {}

        for w in self.wilayah:
            k = norm_kab_key(w["kab_kota"])
            self.by_key[k] = w
            self.by_compact[compact_key(k)] = w
            bare = re.sub(r"^(KAB\.|KOTA)\s+(ADMINISTRASI\s+)?", "", k)
            bare_counts[bare] = bare_counts.get(bare, 0) + 1
            bare_map[bare] = w

        # Juga daftarkan alias ke by_key/by_compact
        for alias, target in KABKOTA_ALIASES.items():
            target_w = self.by_key.get(target) or self.by_compact.get(compact_key(target))
            if target_w:
                self.by_key[alias] = target_w
                self.by_compact[compact_key(alias)] = target_w

        self.unique_bares = sorted(
            [(b, bare_map[b]) for b, c in bare_counts.items() if c == 1 and len(b) >= 4],
            key=lambda x: len(x[0]),
            reverse=True,
        )

        # Muat referensi rumah sakit Pusdatin (unduh sekali jika belum ada)
        self.rs_by_core: dict[str, list[dict]] = {}
        if not RS_REF_CSV.exists():
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            req = urllib.request.Request(RS_REF_URL, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                RS_REF_CSV.write_bytes(resp.read())
        with RS_REF_CSV.open("r", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                c = core_rs(row.get("nama", ""))
                if c:
                    self.rs_by_core.setdefault(c, []).append(row)

    def lookup_kab(self, raw_kab: str) -> dict | None:
        nk = norm_kab_key(raw_kab)
        if nk in self.by_key:
            return self.by_key[nk]
        ck = compact_key(nk)
        if ck in self.by_compact:
            return self.by_compact[ck]
        return None

    def resolve_pusdatin_wilayah(self, wilayah_str: str) -> dict | None:
        """Parse string seperti 'MINAHASA TENGGARA, SULAWESI UTARA' atau 'KOTA BOGOR, JAWA BARAT'."""
        parts = [p.strip().upper() for p in wilayah_str.split(",") if p.strip()]
        if not parts:
            return None
        first = parts[0]
        # Coba langsung (jika sudah ada KOTA / KAB.)
        w = self.lookup_kab(first)
        if w:
            return w
        # Jakarta khusus
        if first.startswith("JAKARTA "):
            w = self.lookup_kab("KOTA " + first)
            if w:
                return w
        # Coba sebagai KAB. <first>, lalu KOTA <first>
        for prefix in ("KAB. ", "KOTA "):
            w = self.lookup_kab(prefix + first)
            if w:
                return w
        return None

    def resolve_rsud(self, rs_name: str) -> dict | None:
        key = rs_name.upper().strip()
        if key in RSUD_EXACT_KABKOTA:
            return self.lookup_kab(RSUD_EXACT_KABKOTA[key])
        if key in RSUP_KABKOTA:
            return self.lookup_kab(RSUP_KABKOTA[key])

        # 1. Explicit KAB./KABUPATEN/KOTA di akhir nama RS
        matches = list(re.finditer(r"\b(KABUPATEN\s+|KAB\.\s*|KOTA\s+)([A-Z0-9\.\-\s]+?)$", key))
        if matches:
            m = matches[-1]
            w = self.lookup_kab(m.group(1) + m.group(2))
            if w:
                return w

        # 2. Cocokkan nama inti RS terhadap data Pusdatin Kemenkes
        c = core_rs(key)
        hits = self.rs_by_core.get(c, [])
        if hits:
            resolved = [self.resolve_pusdatin_wilayah(h.get("wilayah", "")) for h in hits]
            resolved = [r for r in resolved if r is not None]
            if resolved:
                unique_codes = {r["code"]: r for r in resolved}
                if len(unique_codes) == 1:
                    return next(iter(unique_codes.values()))

        # 3. Nama Kab/Kota unik di dalam string RS
        rs_norm = re.sub(r"\bKEP\.\s*", "KEPULAUAN ", key)
        for bare, w in self.unique_bares:
            if re.search(r"(?<![A-Z])" + re.escape(bare) + r"(?![A-Z])", rs_norm):
                return w

        return None


def split_jabatan(jabatan: str) -> tuple[str, str]:
    jabatan = jabatan.strip()
    if " - " in jabatan:
        left, right = jabatan.split(" - ", 1)
        return left.strip(), right.strip()
    return jabatan, ""


def clean_pendidikan(pend: str) -> str:
    parts = [p.strip() for p in pend.split("|") if p.strip()]
    return "; ".join(parts)


def extract_puskesmas_and_kab(seg: str) -> tuple[str, str]:
    """Pisahkan 'PUSKESMAS OKA KAB. FLORES TIMUR' -> ('PUSKESMAS OKA', 'KAB. FLORES TIMUR')."""
    matches = list(re.finditer(r"(?<=\s)(?:KAB\.\s*|KOTA\s+)", seg))
    if not matches:
        return seg.strip(), ""
    last = matches[-1]
    unit_name = seg[: last.start()].strip()
    raw_kab = seg[last.start() :].strip()
    return unit_name, raw_kab


def clean_rows(input_csv: Path, output_csv: Path) -> dict[str, int]:
    resolver = WilayahResolver()
    stats = {"total": 0, "matched": 0, "unmatched": 0}
    unmatched_samples: set[str] = set()

    out_headers = [
        "JENJANG JABATAN",
        "SPESIALISASI / RINCIAN JABATAN",
        "KUALIFIKASI PENDIDIKAN",
        "ALOKASI KEBUTUHAN CPNS",
        "ESELON 1",
        "JENIS FASYANKES",
        "UNIT INDUK / PENGAMPU",
        "UNIT PENEMPATAN",
        "SUB-UNIT / DIREKTORAT",
        "DEPARTEMEN / KSM",
        "KAB/KOTA",
        "PROVINSI",
    ]

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with input_csv.open("r", encoding="utf-8") as fin, output_csv.open(
        "w", encoding="utf-8-sig", newline=""
    ) as fout:
        reader = csv.DictReader(fin)
        writer = csv.writer(fout, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(out_headers)

        for row in reader:
            stats["total"] += 1
            jenjang, spesialisasi = split_jabatan(row["JABATAN"])
            pendidikan = clean_pendidikan(row["KUALIFIKASI PENDIDIKAN"])
            alokasi = row["ALOKASI KEBUTUHAN CPNS"].strip()
            segs = [s.strip() for s in row["SATUAN KERJA"].split("|")]

            eselon1 = segs[0] if len(segs) > 0 else ""
            jenis_fasyankes = ""
            unit_induk = ""
            unit_penempatan = ""
            sub_unit = ""
            departemen = ""
            w: dict | None = None

            if len(segs) == 3 and segs[2].upper().startswith("PUSKESMAS"):
                jenis_fasyankes = "PUSKESMAS"
                unit_induk = segs[1]
                unit_penempatan, raw_kab = extract_puskesmas_and_kab(segs[2])
                w = resolver.lookup_kab(raw_kab)
            elif len(segs) == 3:
                if segs[2].upper().startswith("DIREKTORAT"):
                    jenis_fasyankes = "RSUP / RS VERTIKAL"
                    unit_induk = ""
                    unit_penempatan = segs[1]
                    sub_unit = segs[2]
                    w = resolver.lookup_kab(RSUP_KABKOTA.get(segs[1].upper(), ""))
                else:
                    jenis_fasyankes = "RSUD / RS DAERAH"
                    unit_induk = segs[1]
                    unit_penempatan = segs[2]
                    w = resolver.resolve_rsud(segs[2])
            elif len(segs) == 4:
                jenis_fasyankes = "RSUP / RS VERTIKAL"
                unit_induk = ""
                unit_penempatan = segs[1]
                sub_unit = segs[2]
                departemen = segs[3]
                w = resolver.lookup_kab(RSUP_KABKOTA.get(segs[1].upper(), ""))
            elif len(segs) >= 5:
                jenis_fasyankes = "RSUP / RS VERTIKAL"
                unit_induk = segs[1]
                unit_penempatan = segs[2]
                sub_unit = segs[3]
                departemen = " | ".join(segs[4:])
                w = resolver.lookup_kab(RSUP_KABKOTA.get(segs[2].upper(), ""))

            if w:
                stats["matched"] += 1
                kab_kota = w["kab_kota"]
                provinsi = w["provinsi"]
            else:
                stats["unmatched"] += 1
                kab_kota = ""
                provinsi = ""
                unmatched_samples.add(f"{jenis_fasyankes} | {unit_penempatan} | {row['SATUAN KERJA']}")

            writer.writerow(
                [
                    jenjang,
                    spesialisasi,
                    pendidikan,
                    alokasi,
                    eselon1,
                    jenis_fasyankes,
                    unit_induk,
                    unit_penempatan,
                    sub_unit,
                    departemen,
                    kab_kota,
                    provinsi,
                ]
            )

    if unmatched_samples:
        print(f"PERINGATAN: {len(unmatched_samples)} unit belum terpetakan:")
        for s in sorted(unmatched_samples)[:30]:
            print("  -", s)
    return stats


def main() -> None:
    ap = argparse.ArgumentParser(description="Rapikan CSV kebutuhan teknis CPNS Kemenkes.")
    ap.add_argument(
        "--input",
        type=Path,
        default=BASE_DIR / "output" / "kebutuhan_teknis_all.csv",
        help="File CSV mentah hasil scraping",
    )
    ap.add_argument(
        "--output",
        type=Path,
        default=BASE_DIR / "output" / "kebutuhan_teknis_clean.csv",
        help="File CSV rapi tujuan",
    )
    args = ap.parse_args()
    stats = clean_rows(args.input, args.output)
    print(
        f"Selesai: {stats['total']} baris diproses | "
        f"Terpetakan Kab/Kota & Provinsi: {stats['matched']} | "
        f"Belum terpetakan: {stats['unmatched']} -> {args.output}"
    )


if __name__ == "__main__":
    main()
