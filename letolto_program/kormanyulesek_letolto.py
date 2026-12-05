#!/usr/bin/env python3
"""
Kormányülések összefoglalói – PDF letöltő és rendszerező alkalmazás.

Letölti a kormany.hu oldalakon közzétett kormányülési összefoglaló PDF-eket,
évszám szerinti mappákba rendezi őket, és beszédes, dátumalapú fájlneveket ad
nekik (pl. 2010/2010-05-31_kormanyules.pdf).

Külső könyvtárat nem igényel (kizárólag Python 3 szabványos könyvtárakat használ).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import json
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path

DEFAULT_SOURCES_FILE = Path(__file__).resolve().parent / "sources.json"
DEFAULT_OUT_DIR = Path(__file__).resolve().parent / "letoltott_pdfek"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

MONTHS_HU: dict[str, int] = {
    "január": 1,
    "januar": 1,
    "február": 2,
    "februar": 2,
    "március": 3,
    "marcius": 3,
    "április": 4,
    "aprilis": 4,
    "május": 5,
    "majus": 5,
    "június": 6,
    "junius": 6,
    "július": 7,
    "julius": 7,
    "augusztus": 8,
    "szeptember": 9,
    "október": 10,
    "oktober": 10,
    "november": 11,
    "december": 12,
}

EXCLUDED_LINK_KEYWORDS = (
    "adatkezelesi tajekoztato",
    "sutikezelesi tajekoztato",
    "impresszum",
    "akadalymentesitesi nyilatkozat",
)

QUALIFIERS = (
    ("delelotti", "delelotti"),
    ("delutani", "delutani"),
    ("esti", "esti"),
    ("rendkivuli", "rendkivuli"),
    ("kihelyezett", "kihelyezett"),
)


@dataclass
class PdfEntry:
    year: str
    date_label: str
    filename: str
    title: str
    pdf_url: str
    source_url: str
    size_bytes: int = 0
    status: str = "pending"


class AnchorPdfParser(HTMLParser):
    """Kigyűjti az oldalon található összes <a> hivatkozást és szövegét (a láblécen kívül)."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._current_href: str | None = None
        self._text_parts: list[str] = []
        self._footer_depth: int = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if tag_lower == "footer":
            self._footer_depth += 1
            return
        if self._footer_depth > 0:
            return
        if tag_lower == "a":
            attr_dict = dict(attrs)
            href = attr_dict.get("href")
            if href:
                self._current_href = href.strip()
                self._text_parts = []

    def handle_data(self, data: str) -> None:
        if self._current_href is not None:
            self._text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower == "footer" and self._footer_depth > 0:
            self._footer_depth -= 1
            return
        if tag_lower == "a" and self._current_href is not None:
            text = " ".join("".join(self._text_parts).split())
            self.links.append((self._current_href, text))
            self._current_href = None
            self._text_parts = []


def strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def slugify(text: str) -> str:
    ascii_text = strip_accents(text).lower()
    ascii_text = re.sub(r"[^a-z0-9]+", "_", ascii_text).strip("_")
    return ascii_text or "dokumentum"


def parse_title_to_year_and_filename(title: str, source_url: str) -> tuple[str, str, str]:
    """
    Magyar nyelvű kormányülési címből kinyeri az évszámot, dátumot és a beszédes fájlnevet.
    Példák:
      'Összefoglaló a 2010. május 31-i kormányülésről'
        -> ('2010', '2010-05-31', '2010-05-31_kormanyules.pdf')
      'Összefoglaló a 2010. június 6-7-i kormányülésről'
        -> ('2010', '2010-06-06..07', '2010-06-06-07_kormanyules.pdf')
      'Összefoglaló a 2010. október 6., délelőtti kormányülésről'
        -> ('2010', '2010-10-06', '2010-10-06_delelotti_kormanyules.pdf')
    """
    clean_title = " ".join(title.split())
    ascii_lower = strip_accents(clean_title).lower()

    month_pattern = "|".join(sorted(MONTHS_HU.keys(), key=len, reverse=True))
    date_regex = re.compile(
        rf"(?P<year>19\d{{2}}|20\d{{2}})\.\s*"
        rf"(?P<month>{month_pattern})\s+"
        rf"(?P<day1>\d{{1,2}})"
        rf"(?:\s*[-–]\s*(?:(?P<month2>{month_pattern})\s+)?(?P<day2>\d{{1,2}}))?",
        re.IGNORECASE,
    )

    match = date_regex.search(clean_title)
    if match:
        year = match.group("year")
        month1 = MONTHS_HU[match.group("month").lower()]
        day1 = int(match.group("day1"))
        month2_raw = match.group("month2")
        day2_raw = match.group("day2")

        if day2_raw:
            day2 = int(day2_raw)
            if month2_raw:
                month2 = MONTHS_HU[month2_raw.lower()]
                date_prefix = f"{year}-{month1:02d}-{day1:02d}_{month2:02d}-{day2:02d}"
                date_label = f"{year}-{month1:02d}-{day1:02d}..{month2:02d}-{day2:02d}"
            else:
                date_prefix = f"{year}-{month1:02d}-{day1:02d}-{day2:02d}"
                date_label = f"{year}-{month1:02d}-{day1:02d}..{day2:02d}"
        else:
            date_prefix = f"{year}-{month1:02d}-{day1:02d}"
            date_label = date_prefix

        extra_parts: list[str] = []
        for needle, label in QUALIFIERS:
            if needle in ascii_lower:
                extra_parts.append(label)

        suffix = "_".join(extra_parts + ["kormanyules"])
        return year, date_label, f"{date_prefix}_{suffix}.pdf"

    # Tartalék ág, ha szokatlan a cím formátuma
    year_match = re.search(r"(19\d{2}|20\d{2})", clean_title) or re.search(
        r"(19\d{2}|20\d{2})", source_url
    )
    year = year_match.group(1) if year_match else "egyeb"
    return year, year, f"{slugify(clean_title)[:80]}.pdf"


def fetch_html(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def discover_pdfs_on_page(source_url: str) -> list[PdfEntry]:
    html = fetch_html(source_url)
    parser = AnchorPdfParser()
    parser.feed(html)

    entries: list[PdfEntry] = []
    seen_urls: set[str] = set()

    for href, text in parser.links:
        abs_url = urllib.parse.urljoin(source_url, href)
        parsed_path = urllib.parse.urlparse(abs_url).path.lower()
        if not parsed_path.endswith(".pdf"):
            continue

        norm_text = strip_accents(text).lower()
        if any(keyword in norm_text for keyword in EXCLUDED_LINK_KEYWORDS):
            continue

        if abs_url in seen_urls:
            continue
        seen_urls.add(abs_url)

        title = text or Path(parsed_path).stem
        year, date_label, filename = parse_title_to_year_and_filename(title, source_url)
        entries.append(
            PdfEntry(
                year=year,
                date_label=date_label,
                filename=filename,
                title=title,
                pdf_url=abs_url,
                source_url=source_url,
            )
        )

    return entries


def deduplicate_filenames(entries: list[PdfEntry]) -> list[PdfEntry]:
    """Gondoskodik róla, hogy egyetlen mappán belül se írhassa felül egymást két különböző PDF."""
    used: dict[tuple[str, str], str] = {}
    unique_entries: list[PdfEntry] = []

    for entry in entries:
        key = (entry.year, entry.filename)
        if key in used and used[key] == entry.pdf_url:
            continue  # Ugyanaz a PDF több forrásoldalon is szerepelt
        if key in used:
            stem = Path(entry.filename).stem
            counter = 2
            while (entry.year, f"{stem}_{counter}.pdf") in used:
                counter += 1
            entry.filename = f"{stem}_{counter}.pdf"
            key = (entry.year, entry.filename)
        used[key] = entry.pdf_url
        unique_entries.append(entry)

    return unique_entries


def download_single_pdf(entry: PdfEntry, out_dir: Path, retries: int = 3) -> PdfEntry:
    year_dir = out_dir / entry.year
    year_dir.mkdir(parents=True, exist_ok=True)
    target_path = year_dir / entry.filename

    if target_path.exists() and target_path.stat().st_size > 100:
        with target_path.open("rb") as f:
            if f.read(5) == b"%PDF-":
                entry.size_bytes = target_path.stat().st_size
                entry.status = "skipped_existing"
                return entry

    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(entry.pdf_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=40) as resp:
                data = resp.read()
            if not data.startswith(b"%PDF-"):
                raise ValueError("A letöltött tartalom nem érvényes PDF fájl.")
            tmp_path = target_path.with_suffix(".pdf.part")
            tmp_path.write_bytes(data)
            tmp_path.replace(target_path)
            entry.size_bytes = len(data)
            entry.status = "downloaded"
            return entry
        except Exception as exc:
            last_err = exc
            if attempt == retries:
                entry.status = f"error: {last_err}"
    return entry


def load_urls(sources_file: Path) -> list[str]:
    if not sources_file.exists():
        return []
    data = json.loads(sources_file.read_text(encoding="utf-8"))
    return list(data.get("urls", []))


def save_urls(sources_file: Path, urls: list[str]) -> None:
    sources_file.write_text(
        json.dumps({"urls": urls}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def write_catalogs(entries: list[PdfEntry], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    sorted_entries = sorted(entries, key=lambda e: (e.year, e.filename))

    csv_path = out_dir / "jegyzek.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["ev", "datum", "fajlnev", "eredeti_cim", "meret_bajt", "pdf_url", "forras_oldal"]
        )
        for e in sorted_entries:
            writer.writerow(
                [
                    e.year,
                    e.date_label,
                    f"{e.year}/{e.filename}",
                    e.title,
                    e.size_bytes,
                    e.pdf_url,
                    e.source_url,
                ]
            )

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps([asdict(e) for e in sorted_entries], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Kormányülések összefoglaló PDF-jeinek letöltése és dátum szerinti rendszerezése."
    )
    parser.add_argument(
        "--sources",
        type=Path,
        default=DEFAULT_SOURCES_FILE,
        help="A forrás URL-eket tartalmazó JSON fájl (alapértelmezett: sources.json)",
    )
    parser.add_argument(
        "--add-url",
        action="append",
        default=[],
        metavar="URL",
        help="Új kormany.hu oldal hozzáadása és elmentése a sources.json fájlba (pl. 2013-as év)",
    )
    parser.add_argument(
        "--url",
        action="append",
        default=[],
        metavar="URL",
        help="Csak a megadott URL(ek) feldolgozása a sources.json módosítása nélkül",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Célmappa a letöltött PDF-eknek (alapértelmezett: ./letoltott_pdfek)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=6,
        help="Párhuzamos letöltési szálak száma (alapértelmezett: 6)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Csak kilistázza a talált PDF-eket és generált fájlneveket letöltés nélkül",
    )
    args = parser.parse_args()

    if args.url:
        target_urls = args.url
    else:
        target_urls = load_urls(args.sources)
        if args.add_url:
            added = False
            for new_u in args.add_url:
                new_u = new_u.strip()
                if new_u and new_u not in target_urls:
                    target_urls.append(new_u)
                    added = True
                    print(f"[+] Új URL hozzáadva a konfigurációhoz: {new_u}")
            if added:
                save_urls(args.sources, target_urls)

    if not target_urls:
        print("Hiba: Nincs megadva egyetlen forrás URL sem.", file=sys.stderr)
        return 1

    all_entries: list[PdfEntry] = []
    for url in target_urls:
        print(f"[*] Oldal lekérése: {url}")
        try:
            page_entries = discover_pdfs_on_page(url)
            print(f"    -> {len(page_entries)} kormányülési PDF hivatkozás található.")
            all_entries.extend(page_entries)
        except urllib.error.URLError as exc:
            print(f"    [!] Hiba az oldal elérésekor ({url}): {exc}", file=sys.stderr)
            return 1

    entries = deduplicate_filenames(all_entries)
    print(f"\n[*] Összes egyedi dokumentum: {len(entries)} db")

    if args.dry_run:
        for e in entries:
            print(f"  {e.year}/{e.filename}  <-  {e.title}")
        return 0

    completed = 0
    errors: list[PdfEntry] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        future_map = {
            pool.submit(download_single_pdf, entry, args.out_dir): entry for entry in entries
        }
        for future in concurrent.futures.as_completed(future_map):
            res = future.result()
            completed += 1
            if res.status.startswith("error"):
                errors.append(res)
                print(f"  [{completed}/{len(entries)}] HIBA: {res.year}/{res.filename} ({res.status})")
            else:
                kb = res.size_bytes / 1024
                print(f"  [{completed}/{len(entries)}] OK: {res.year}/{res.filename} ({kb:.1f} KB)")

    write_catalogs(entries, args.out_dir)

    total_mb = sum(e.size_bytes for e in entries) / (1024 * 1024)
    print(f"\n[✓] Kész! Mentve ide: {args.out_dir}")
    print(f"    Sikeres: {len(entries) - len(errors)}/{len(entries)} PDF ({total_mb:.2f} MB)")
    print(f"    Katalógus: {args.out_dir / 'jegyzek.csv'}")

    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
