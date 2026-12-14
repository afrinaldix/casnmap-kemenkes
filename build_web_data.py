#!/usr/bin/env python3
"""
Membangun dataset siap-pakai untuk Web App Standalone CASNMap Kemenkes:
- web/data/provinces.geojson : Poligon 38 provinsi dengan properti PROVINSI ternormalisasi
- web/data/formations.json   : 8.560 formasi ter-geocode (koordinat RS Pusdatin + centroid 514 Kab/Kota)
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import re

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUT_CSV = BASE_DIR / "output" / "kebutuhan_teknis_clean.csv"
WEB_DATA_DIR = BASE_DIR / "web" / "data"

# Nama provinsi di GeoJSON -> nama baku di kebutuhan_teknis_clean.csv
PROV_GEOJSON_ALIASES = {
    "DAERAH ISTIMEWA YOGYAKARTA": "DAERAH ISTIMEWA YOGYAKARTA",
    "DI YOGYAKARTA": "DAERAH ISTIMEWA YOGYAKARTA",
    "DKI JAKARTA": "DKI JAKARTA",
    "KEP. BANGKA BELITUNG": "KEPULAUAN BANGKA BELITUNG",
    "KEP. RIAU": "KEPULAUAN RIAU",
    "NANGGROE ACEH DARUSSALAM": "ACEH",
}


def compact(s: str) -> str:
    s = s.upper().strip()
    s = re.sub(r"^KABUPATEN\s+", "KAB ", s)
    s = re.sub(r"^KAB\.\s*", "KAB ", s)
    s = re.sub(r"\bADMINISTRASI\b", "", s)
    s = re.sub(r"\bADM\.\b", "", s)
    s = re.sub(r"\bKEP\.\s*", "KEPULAUAN ", s)
    s = re.sub(r"[^A-Z0-9]", "", s)
    return s


def core_rs(name: str) -> str:
    s = name.upper().strip()
    s = re.sub(
        r"^(RUMAH\s+SAKIT|RS)\s+(UMUM\s+DAERAH|UMUM\s+PUSAT|UMUM|DAERAH|KHUSUS|KELAS\s+D\s+PRATAMA|KELAS\s+D|PRATAMA|BERGERAK|JIWA|PARU|MATA|KANKER|JANTUNG|ANAK\s+DAN\s+BUNDA|OTAK|ORTOPEDI|PUSAT\s+OTAK|PENYAKIT\s+INFEKSI|KETERGANTUNGAN\s+OBAT)\s+",
        "",
        s,
    )
    s = re.sub(r"^(RSUD|RSUP|RSU|RSD|RSJ|RSP|RSK|RS)\s+", "", s)
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def is_valid_id_coord(lat: float, lng: float) -> bool:
    return -11.5 <= lat <= 6.5 and 94.5 <= lng <= 141.5


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def main() -> None:
    WEB_DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Load 514 official Ibukota Kabupaten/Kota coordinates
    ibukota_list = json.loads((DATA_DIR / "ibukota_kabkota.json").read_text(encoding="utf-8"))
    reg_coords: dict[str, tuple[float, float, str]] = {}
    for rg in ibukota_list:
        lat, lng = float(rg["lat"]), float(rg["lng"])
        if not is_valid_id_coord(lat, lng):
            continue
        reg_coords[compact(rg["nama"])] = (lat, lng, rg.get("ibukota", ""))

    # Fallback aliases for any spelling variations
    extra_reg_aliases = {
        "KABKUBURAYA": "KABKUBURAYA",
        "KABTOBA": "KABTOBA",
        "KABPASANGKAYU": "KABPASANGKAYU",
        "KABKEPULAUANTANIMBAR": "KABKEPULAUANTANIMBAR",
        "KOTAADMJAKARTAPUSAT": "KOTAJAKARTAPUSAT",
        "KOTAADMJAKARTAUTARA": "KOTAJAKARTAUTARA",
        "KOTAADMJAKARTABARAT": "KOTAJAKARTABARAT",
        "KOTAADMJAKARTASELATAN": "KOTAJAKARTASELATAN",
        "KOTAADMJAKARTATIMUR": "KOTAJAKARTATIMUR",
    }
    for k, target in extra_reg_aliases.items():
        if k not in reg_coords and target in reg_coords:
            reg_coords[k] = reg_coords[target]

    reg_coords.setdefault("KABOGANKOMERINGILIR", (-3.3833, 104.8333, "Kayu Agung"))

    # 2. Load Pusdatin RS coordinates
    rs_coords: dict[str, list[tuple[float, float]]] = {}
    with (DATA_DIR / "rumah_sakit_ref.csv").open("r", encoding="utf-8", errors="replace") as f:
        for row in csv.DictReader(f):
            try:
                lat = float(row.get("lokasi.lat", "").strip())
                lng = float(row.get("lokasi.lon", "").strip())
            except ValueError:
                continue
            if not is_valid_id_coord(lat, lng):
                continue
            c = core_rs(row.get("nama", ""))
            if c:
                rs_coords.setdefault(c, []).append((lat, lng))

    # 3. Read cleaned CSV and geocode every row
    with OUT_CSV.open("r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    # Track duplicates at same kab centroid for tiny spiral jitter
    kab_seen_count: dict[str, int] = {}
    kab_directory: dict[str, list] = {}
    records = []
    missing_coords = set()
    rs_exact_count = 0
    kab_area_count = 0

    for idx, r in enumerate(rows, start=1):
        kab = r["KAB/KOTA"].strip()
        prov = r["PROVINSI"].strip()
        jenis = r["JENIS FASYANKES"].strip()
        unit = r["UNIT PENEMPATAN"].strip()

        ck = compact(kab)
        base_coord = reg_coords.get(ck)
        if not base_coord:
            # Try stripping KAB/KOTA prefix
            bare = re.sub(r"^(KAB|KOTA)", "", ck)
            for rk, rv in reg_coords.items():
                if re.sub(r"^(KAB|KOTA)", "", rk) == bare:
                    base_coord = rv
                    break

        if not base_coord:
            missing_coords.add(f"{kab} ({prov})")
            base_coord = (-2.5, 118.0, "")

        base_lat, base_lng, ibukota_name = base_coord
        if kab not in kab_directory:
            kab_directory[kab] = [round(base_lat, 5), round(base_lng, 5), prov, ibukota_name]

        lat, lng = base_lat, base_lng
        prec = "Area Kab/Kota"

        # Try exact hospital coordinate for RSUP / RSUD (must be within 120 km of kab ibukota to reject bad Pusdatin lat/lon!)
        if jenis != "PUSKESMAS":
            c = core_rs(unit)
            candidates = rs_coords.get(c, [])
            best = None
            best_dist = 1e9
            for clat, clng in candidates:
                d = haversine_km(base_lat, base_lng, clat, clng)
                if d < best_dist:
                    best_dist = d
                    best = (clat, clng)
            if best and best_dist <= 120.0:
                lat, lng = best
                prec = "Titik RS"
                rs_exact_count += 1
            else:
                kab_area_count += 1
        else:
            kab_area_count += 1

        if prec == "Area Kab/Kota":
            n = kab_seen_count.get(kab, 0)
            kab_seen_count[kab] = n + 1
            if n > 0:
                angle = n * 2.399963229728653  # golden angle
                radius = min(0.0018 * math.sqrt(n), 0.045)
                lat += radius * math.cos(angle)
                lng += radius * math.sin(angle)

        records.append(
            {
                "id": idx,
                "j": r["JENJANG JABATAN"].strip(),
                "s": r["SPESIALISASI / RINCIAN JABATAN"].strip(),
                "p": r["KUALIFIKASI PENDIDIKAN"].strip(),
                "q": int(r["ALOKASI KEBUTUHAN CPNS"]),
                "e": r["ESELON 1"].strip(),
                "t": jenis,
                "i": r["UNIT INDUK / PENGAMPU"].strip(),
                "u": unit,
                "su": r["SUB-UNIT / DIREKTORAT"].strip(),
                "d": r["DEPARTEMEN / KSM"].strip(),
                "k": kab,
                "pr": prov,
                "la": round(lat, 5),
                "ln": round(lng, 5),
                "pc": 1 if prec == "Titik RS" else 0,
            }
        )

    # 4. Normalize provinces.geojson so PROVINSI matches our 38 prov names 100%
    geo = json.loads((DATA_DIR / "provinces_geojson.geojson").read_text(encoding="utf-8"))
    csv_provs = set(r["pr"] for r in records)
    geo_provs = set()
    for feat in geo["features"]:
        raw_p = str(feat["properties"].get("PROVINSI", "")).upper().strip()
        norm_p = PROV_GEOJSON_ALIASES.get(raw_p, raw_p)
        feat["properties"]["PROVINSI"] = norm_p
        geo_provs.add(norm_p)

    unmatched_geo = csv_provs - geo_provs
    print(f"Total records: {len(records)} | Titik RS: {rs_exact_count} | Area Kab/Kota: {kab_area_count}")
    print(f"Missing kab coords: {len(missing_coords)}", sorted(missing_coords)[:10])
    print(f"Provinces matched in GeoJSON: {len(csv_provs & geo_provs)} / {len(csv_provs)} | Unmatched: {unmatched_geo}")

    payload = {
        "meta": {
            "source": "https://casn.kemkes.go.id/KebutuhanTeknis.rpd",
            "category": "Tenaga Medis CPNS Kemenkes",
            "totalFormations": len(records),
            "totalQuota": sum(r["q"] for r in records),
            "exactRsCount": rs_exact_count,
            "areaKabCount": kab_area_count,
        },
        "kabCoords": kab_directory,
        "items": records,
    }

    out_json = WEB_DATA_DIR / "formations.json"
    out_json.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    out_geo = WEB_DATA_DIR / "provinces.geojson"
    out_geo.write_text(json.dumps(geo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    print(f"Saved {out_json} ({out_json.stat().st_size / 1024:.1f} KB)")
    print(f"Saved {out_geo} ({out_geo.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
