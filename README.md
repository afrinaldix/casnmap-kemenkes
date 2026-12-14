# CASN Kemenkes — Scraper Formasi Kebutuhan Teknis

Proyek ini digunakan untuk mengambil data tabel formasi CPNS dari halaman:
- **Tenaga Medis (default):** `https://casn.kemkes.go.id/KebutuhanTeknis.rpd` (8.560 baris)
- **Tenaga Kesehatan (opsional):** `https://casn.kemkes.go.id/Kebutuhan.rpd` (1.362 baris)

## Cara Kerja Halaman Sumber
Halaman `KebutuhanTeknis.rpd` memuat seluruh baris data secara langsung di dalam HTML `<table id="tblformasi">` lalu memproses paginasi & pencarian di sisi klien menggunakan jQuery DataTables (tanpa endpoint AJAX, tanpa login, dan tanpa CAPTCHA).

Kolom tabel:
1. `JABATAN`
2. `KUALIFIKASI PENDIDIKAN`
3. `ALOKASI KEBUTUHAN CPNS`
4. `SATUAN KERJA`

## Struktur Folder
```text
casn_kemkes_scraper/
├── README.md
├── fetch_kebutuhan_teknis.ps1      # Skrip PowerShell (native Windows, tanpa instalasi tambahan)
├── fetch_kebutuhan_teknis.py       # Skrip Python 3 (standard library saja)
└── output/
    └── kebutuhan_teknis_1_100.csv  # Hasil ekstraksi baris 1-100 dalam format CSV
```

## Cara Menjalankan

### 1. Menggunakan PowerShell (Windows bawaan)
Ambil baris 1–100:
```powershell
cd casn_kemkes_scraper
powershell -ExecutionPolicy Bypass -File .\fetch_kebutuhan_teknis.ps1 -StartRow 1 -EndRow 100 -OutputPath .\output\kebutuhan_teknis_1_100.csv
```

Ambil seluruh data (8.560 baris):
```powershell
powershell -ExecutionPolicy Bypass -File .\fetch_kebutuhan_teknis.ps1 -All -OutputPath .\output\kebutuhan_teknis_all.csv
```

Ambil halaman Tenaga Kesehatan (`Kebutuhan.rpd`):
```powershell
powershell -ExecutionPolicy Bypass -File .\fetch_kebutuhan_teknis.ps1 -Url "https://casn.kemkes.go.id/Kebutuhan.rpd" -All -OutputPath .\output\kebutuhan_nakes_all.csv
```

### 2. Menggunakan Python 3 (via Python bawaan QGIS)
```powershell
$env:PYTHONHOME = "C:\Program Files\QGIS 3.44.13\apps\Python312"
& "C:\Program Files\QGIS 3.44.13\bin\python.exe" .\fetch_kebutuhan_teknis.py --start 1 --end 100 --output .\output\kebutuhan_teknis_1_100.csv
```

Untuk mengambil semua baris:
```powershell
$env:PYTHONHOME = "C:\Program Files\QGIS 3.44.13\apps\Python312"
& "C:\Program Files\QGIS 3.44.13\bin\python.exe" .\fetch_kebutuhan_teknis.py --all --output .\output\kebutuhan_teknis_all.csv
```
