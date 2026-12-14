#!/usr/bin/env python3
"""
Mengekspor kebutuhan_teknis_clean.csv ke format Excel (.xlsx) yang rapi:
- Sheet 1: Data Formasi (8.560 baris, header terformat, freeze panes, auto-filter, angka integer)
- Sheet 2: Ringkasan Provinsi (rekap otomatis berbasis rumus Excel COUNTIF/SUMIF/SUMIFS)
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

BASE_DIR = Path(__file__).resolve().parent

HEADER_FILL = PatternFill("solid", fgColor="0E5A5A")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
TOTAL_FILL = PatternFill("solid", fgColor="E6F2F2")
TOTAL_FONT = Font(name="Calibri", size=11, bold=True, color="000000")
BODY_FONT = Font(name="Calibri", size=10)
THIN_BORDER = Border(
    left=Side(style="thin", color="D9D9D9"),
    right=Side(style="thin", color="D9D9D9"),
    top=Side(style="thin", color="D9D9D9"),
    bottom=Side(style="thin", color="D9D9D9"),
)


def export_xlsx(input_csv: Path, output_xlsx: Path) -> tuple[int, int]:
    with input_csv.open("r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        headers = next(reader)
        rows = list(reader)

    wb = Workbook()

    # --- Sheet 1: Data Formasi ---
    ws = wb.active
    ws.title = "Data Formasi"
    ws.views.sheetView[0].showGridLines = True

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[1].height = 28

    alokasi_idx = headers.index("ALOKASI KEBUTUHAN CPNS")
    prov_idx = headers.index("PROVINSI")

    max_lens = [len(h) for h in headers]
    prov_set: set[str] = set()

    for r_idx, row in enumerate(rows, start=2):
        converted = list(row)
        try:
            converted[alokasi_idx] = int(converted[alokasi_idx])
        except ValueError:
            pass
        prov_set.add(row[prov_idx])
        ws.append(converted)

        alokasi_cell = ws.cell(row=r_idx, column=alokasi_idx + 1)
        alokasi_cell.number_format = "#,##0"
        alokasi_cell.alignment = Alignment(horizontal="right")

        for c_idx, val in enumerate(row):
            if len(val) > max_lens[c_idx]:
                max_lens[c_idx] = len(val)

    last_row = len(rows) + 1
    last_col_letter = get_column_letter(len(headers))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{last_col_letter}{last_row}"

    col_caps = {
        "JENJANG JABATAN": 28,
        "SPESIALISASI / RINCIAN JABATAN": 42,
        "KUALIFIKASI PENDIDIKAN": 40,
        "ALOKASI KEBUTUHAN CPNS": 16,
        "ESELON 1": 38,
        "JENIS FASYANKES": 20,
        "UNIT INDUK / PENGAMPU": 40,
        "UNIT PENEMPATAN": 38,
        "SUB-UNIT / DIREKTORAT": 34,
        "DEPARTEMEN / KSM": 34,
        "KAB/KOTA": 28,
        "PROVINSI": 24,
    }
    for col_idx, h in enumerate(headers, start=1):
        cap = col_caps.get(h, 35)
        width = min(max(max_lens[col_idx - 1] + 3, 12), cap)
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    # --- Sheet 2: Ringkasan Provinsi ---
    ws2 = wb.create_sheet(title="Ringkasan Provinsi")
    summary_headers = [
        "PROVINSI",
        "JUMLAH BARIS FORMASI",
        "TOTAL ALOKASI CPNS",
        "ALOKASI PUSKESMAS",
        "ALOKASI RSUD / RS DAERAH",
        "ALOKASI RSUP / RS VERTIKAL",
    ]
    ws2.append(summary_headers)
    for col_idx in range(1, len(summary_headers) + 1):
        cell = ws2.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws2.row_dimensions[1].height = 28

    alokasi_col = get_column_letter(headers.index("ALOKASI KEBUTUHAN CPNS") + 1)
    jenis_col = get_column_letter(headers.index("JENIS FASYANKES") + 1)
    prov_col = get_column_letter(headers.index("PROVINSI") + 1)

    data_prov_range = f"'Data Formasi'!${prov_col}$2:${prov_col}${last_row}"
    data_alok_range = f"'Data Formasi'!${alokasi_col}$2:${alokasi_col}${last_row}"
    data_jenis_range = f"'Data Formasi'!${jenis_col}$2:${jenis_col}${last_row}"

    provs_sorted = sorted(prov_set)
    for idx, prov in enumerate(provs_sorted, start=2):
        ws2.append(
            [
                prov,
                f"=COUNTIF({data_prov_range},A{idx})",
                f"=SUMIF({data_prov_range},A{idx},{data_alok_range})",
                f'=SUMIFS({data_alok_range},{data_prov_range},A{idx},{data_jenis_range},"PUSKESMAS")',
                f'=SUMIFS({data_alok_range},{data_prov_range},A{idx},{data_jenis_range},"RSUD / RS DAERAH")',
                f'=SUMIFS({data_alok_range},{data_prov_range},A{idx},{data_jenis_range},"RSUP / RS VERTIKAL")',
            ]
        )
        for c_idx in range(1, 7):
            cell = ws2.cell(row=idx, column=c_idx)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if c_idx >= 2:
                cell.number_format = "#,##0"
                cell.alignment = Alignment(horizontal="right")

    total_row = len(provs_sorted) + 2
    ws2.append(
        [
            "TOTAL",
            f"=SUM(B2:B{total_row - 1})",
            f"=SUM(C2:C{total_row - 1})",
            f"=SUM(D2:D{total_row - 1})",
            f"=SUM(E2:E{total_row - 1})",
            f"=SUM(F2:F{total_row - 1})",
        ]
    )
    for c_idx in range(1, 7):
        cell = ws2.cell(row=total_row, column=c_idx)
        cell.fill = TOTAL_FILL
        cell.font = TOTAL_FONT
        cell.border = THIN_BORDER
        if c_idx >= 2:
            cell.number_format = "#,##0"
            cell.alignment = Alignment(horizontal="right")

    ws2.freeze_panes = "A2"
    ws2.auto_filter.ref = f"A1:F{total_row - 1}"
    for col_idx, w in enumerate((28, 22, 22, 22, 26, 26), start=1):
        ws2.column_dimensions[get_column_letter(col_idx)].width = w

    output_xlsx.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_xlsx)
    return len(rows), len(provs_sorted)


def main() -> None:
    ap = argparse.ArgumentParser(description="Konversi CSV bersih ke Excel (.xlsx).")
    ap.add_argument("--input", type=Path, default=BASE_DIR / "output" / "kebutuhan_teknis_clean.csv")
    ap.add_argument("--output", type=Path, default=BASE_DIR / "output" / "kebutuhan_teknis_clean.xlsx")
    args = ap.parse_args()
    n_rows, n_provs = export_xlsx(args.input, args.output)
    print(f"Berhasil membuat {args.output} ({n_rows} baris, {n_provs} provinsi)")


if __name__ == "__main__":
    main()
