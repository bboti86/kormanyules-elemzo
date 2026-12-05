#!/usr/bin/env python3
"""
Évenként egyetlen közös, könyvjelzőzött (tartalomjegyzékkel ellátott) PDF-fé fűzi össze
a letöltött kormányülési összefoglalókat (pl. 2010_osszes_kormanyules.pdf).

Szükséges csomag: pypdf (pip install pypdf)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pypdf import PdfReader, PdfWriter

DEFAULT_IN_DIR = Path(__file__).resolve().parent / "letoltott_pdfek"


def load_titles_map(in_dir: Path) -> dict[tuple[str, str], str]:
    manifest_path = in_dir / "manifest.json"
    if not manifest_path.exists():
        return {}
    items = json.loads(manifest_path.read_text(encoding="utf-8"))
    mapping: dict[tuple[str, str], str] = {}
    for item in items:
        year = str(item.get("year", ""))
        fname = str(item.get("filename", ""))
        date_label = str(item.get("date_label", ""))
        title = str(item.get("title", fname))
        mapping[(year, fname)] = f"{date_label} – {title}" if date_label else title
    return mapping


def merge_year_folder(
    year_dir: Path,
    out_path: Path,
    titles_map: dict[tuple[str, str], str],
) -> tuple[int, int]:
    pdfs = sorted(year_dir.glob("*.pdf"))
    if not pdfs:
        return 0, 0

    writer = PdfWriter()
    total_pages = 0

    for pdf_path in pdfs:
        bookmark = titles_map.get((year_dir.name, pdf_path.name), pdf_path.stem)
        reader = PdfReader(str(pdf_path), strict=False)
        start_page = total_pages
        for page in reader.pages:
            writer.add_page(page)
        writer.add_outline_item(title=bookmark, page_number=start_page)
        total_pages += len(reader.pages)

    writer.add_metadata(
        {
            "/Title": f"{year_dir.name}-es kormányülések összefoglalói",
            "/Subject": f"Magyarország Kormánya – {year_dir.name}. évi kormányülések összefoglalói",
        }
    )

    tmp_path = out_path.with_suffix(".pdf.part")
    with tmp_path.open("wb") as f:
        writer.write(f)
    tmp_path.replace(out_path)

    return len(pdfs), total_pages


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Évenként egyetlen közös PDF-be fűzi össze a kormányülési összefoglalókat."
    )
    parser.add_argument(
        "--in-dir",
        type=Path,
        default=DEFAULT_IN_DIR,
        help="A letöltött PDF-ek mappája (alapértelmezett: ./letoltott_pdfek)",
    )
    args = parser.parse_args()

    if not args.in_dir.exists():
        print(f"Hiba: A mappa nem található: {args.in_dir}", file=sys.stderr)
        return 1

    titles_map = load_titles_map(args.in_dir)
    year_dirs = sorted(p for p in args.in_dir.iterdir() if p.is_dir() and p.name.isdigit())

    if not year_dirs:
        print("Nem találhatóak évszám szerinti almappák.", file=sys.stderr)
        return 1

    for year_dir in year_dirs:
        out_pdf = args.in_dir / f"{year_dir.name}_osszes_kormanyules.pdf"
        print(f"[*] Összefűzés ({year_dir.name})...")
        doc_count, page_count = merge_year_folder(year_dir, out_pdf, titles_map)
        size_mb = out_pdf.stat().st_size / (1024 * 1024)
        print(
            f"    [✓] {out_pdf.name}: {doc_count} ülés, {page_count} oldal ({size_mb:.2f} MB)"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
