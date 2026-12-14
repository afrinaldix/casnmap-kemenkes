#!/usr/bin/env python3
"""
Scraper tabel Formasi / Kebutuhan CPNS Kemenkes (https://casn.kemkes.go.id/KebutuhanTeknis.rpd).
Hanya menggunakan Python standard library (tanpa pip install).
"""

from __future__ import annotations

import argparse
import csv
from html.parser import HTMLParser
from pathlib import Path
import re
import urllib.request

DEFAULT_URL = "https://casn.kemkes.go.id/KebutuhanTeknis.rpd"
DEFAULT_TABLE_ID = "tblformasi"


class TableParser(HTMLParser):
    """Parse header (thead th) dan baris data (tbody tr > td) dari <table id='tblformasi'>."""

    def __init__(self, target_table_id: str) -> None:
        super().__init__(convert_charrefs=True)
        self.target_table_id = target_table_id
        self.in_target_table = False
        self.table_depth = 0
        self.section: str | None = None  # "thead" | "tbody" | None
        self.in_row = False
        self.in_cell = False
        self.current_cell_parts: list[str] = []
        self.current_row: list[str] = []
        self.headers: list[str] = []
        self.rows: list[list[str]] = []

    @staticmethod
    def _clean(text: str) -> str:
        return re.sub(r"\s+", " ", text).strip()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attr_map = dict(attrs)
        if tag == "table":
            if self.in_target_table:
                self.table_depth += 1
            elif attr_map.get("id") == self.target_table_id:
                self.in_target_table = True
                self.table_depth = 1
            return

        if not self.in_target_table or self.table_depth != 1:
            return

        if tag in ("thead", "tbody"):
            self.section = tag
        elif tag == "tr":
            self.in_row = True
            self.current_row = []
        elif tag in ("th", "td") and self.in_row:
            self.in_cell = True
            self.current_cell_parts = []
        elif tag == "br" and self.in_cell:
            self.current_cell_parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "table" and self.in_target_table:
            self.table_depth -= 1
            if self.table_depth == 0:
                self.in_target_table = False
                self.section = None
            return

        if not self.in_target_table or self.table_depth != 1:
            return

        if tag in ("thead", "tbody"):
            self.section = None
        elif tag in ("th", "td") and self.in_cell:
            self.in_cell = False
            self.current_row.append(self._clean("".join(self.current_cell_parts)))
        elif tag == "tr" and self.in_row:
            self.in_row = False
            if self.current_row:
                if self.section == "thead" and not self.headers:
                    self.headers = self.current_row
                elif self.section == "tbody" or (self.section is None and self.headers):
                    self.rows.append(self.current_row)

    def handle_data(self, data: str) -> None:
        if self.in_cell:
            self.current_cell_parts.append(data)


def fetch_html(url: str, timeout: int = 60) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def parse_table(html: str, table_id: str = DEFAULT_TABLE_ID) -> tuple[list[str], list[list[str]]]:
    parser = TableParser(table_id)
    parser.feed(html)
    parser.close()
    if not parser.headers:
        raise ValueError(f"Tabel dengan id='{table_id}' tidak ditemukan atau header kosong.")
    return parser.headers, parser.rows


def save_csv(headers: list[str], rows: list[list[str]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(headers)
        writer.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Ambil data tabel Formasi CPNS Kemenkes dan simpan ke CSV."
    )
    ap.add_argument("--url", default=DEFAULT_URL, help=f"URL sumber (default: {DEFAULT_URL})")
    ap.add_argument("--input-html", type=Path, help="Baca dari file HTML lokal (opsional, untuk uji offline)")
    ap.add_argument("--table-id", default=DEFAULT_TABLE_ID, help=f"ID tabel HTML (default: {DEFAULT_TABLE_ID})")
    ap.add_argument("--start", type=int, default=1, help="Baris awal (1-based, default: 1)")
    ap.add_argument("--end", type=int, default=100, help="Baris akhir (1-based, default: 100; pakai --all untuk semua)")
    ap.add_argument("--all", action="store_true", help="Simpan seluruh baris tanpa pemotongan")
    ap.add_argument(
        "--no-sort",
        action="store_true",
        help="Jangan urutkan berdasarkan kolom pertama (default: urut ascending seperti tampilan DataTables)",
    )
    ap.add_argument(
        "--output",
        type=Path,
        default=Path("output/kebutuhan_teknis_1_100.csv"),
        help="Path file CSV tujuan (default: output/kebutuhan_teknis_1_100.csv)",
    )
    args = ap.parse_args()

    html = args.input_html.read_text(encoding="utf-8") if args.input_html else fetch_html(args.url)
    headers, rows = parse_table(html, args.table_id)

    if not args.no_sort:
        rows.sort(key=lambda r: (r[0].lower() if r else ""))

    total = len(rows)
    if args.all:
        selected = rows
        label = f"1-{total}"
    else:
        start_idx = max(0, args.start - 1)
        end_idx = min(total, args.end)
        selected = rows[start_idx:end_idx]
        label = f"{start_idx + 1}-{end_idx}"

    save_csv(headers, selected, args.output)
    print(f"Berhasil menyimpan {len(selected)} baris ({label} dari total {total}) ke {args.output}")


if __name__ == "__main__":
    main()
