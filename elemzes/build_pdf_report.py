#!/usr/bin/env python3
"""Teljes, névtelenített (anonim) PDF-riport generáló.

A szkript a weboldal teljes tartalmát (minden fejezetet, mind a 21 R-diagramot,
az AI-javítás hatásának teljes kimutatását, a teljes 116 fős „Ki kicsoda”
névtárat, a 88 magyar települést, a 44 külföldi országot, valamint a 126
kormányülés tételes jegyzékét és napirendi pontjait) nyomdai minőségű, A4-es
PDF dokumentummá alakítja, miközben:

  1. eltávolít minden domainnevet, GitHub-linket, felhasználónevet, fájlelérést,
     interaktív webes gombot/keresőmezőt és külső URI-annotációt;
  2. kitöröl minden PDF metaadatot (Author, Creator, Producer, Title, Subject,
     Keywords, CreationDate, ModDate, XMP XML stream, PDF Trailer ID-ket
     nullázott/determinisztikus értékre cseréli);
  3. ellenőrzi a kész PDF szövegét, hivatkozásait és nyers bájtjait, hogy
     egyetlen azonosító karakterlánc se maradhasson benne.

Kimenet (alapértelmezetten):
  elemzes/kormanyulesek_2010_2012_teljes_elemzes.pdf
  (A .gitignore *.pdf szabálya miatt nem kerül véletlenül git commitba, de
  igény szerint másolható / megosztható.)

Futtatás:
  python3 -m elemzes.build_pdf_report [--out /eleresi/ut/riport.pdf]
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import http.server
import re
import socketserver
import threading
from pathlib import Path

import pymupdf  # PyMuPDF
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
DEFAULT_OUT = ROOT / "elemzes" / "kormanyulesek_2010_2012_teljes_elemzes.pdf"

FORBIDDEN_PATTERNS = [
    r"github",
    r"bboti",
    r"antigravity",
    r"jetski",
    r"devbox",
    r"localhost",
    r"127\.0\.0\.1",
    r"kormanyules-elemzo",
    r"build_ai_changes_report",
    r"kormany\.hu",
    r"https?://",
    r"mailto:",
]


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        pass


@contextlib.contextmanager
def serve_docs(directory: Path):
    handler = functools.partial(_QuietHandler, directory=str(directory))
    with socketserver.TCPServer(("127.0.0.1", 0), handler) as httpd:
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{port}"
        finally:
            httpd.shutdown()


PRINT_DOM_PREP_JS = r"""
(allMeetings) => {
  // 1. Navigáció, OCR-váltó gombok, keresőmezők, letöltő chipek, lightbox, lábléc eltávolítása
  const removeSelectors = [
    '#top-nav',
    '#ocr-edition-banner',
    '.figure-actions',
    '.directory-controls',
    '.directory-status button',
    '.explorer-controls',
    '.quick-tags',
    '.explorer-status button',
    '.load-more-wrap',
    '#figure-lightbox',
    '.site-footer',
  ];
  removeSelectors.forEach((sel) => {
    document.querySelectorAll(sel).forEach((el) => el.remove());
  });

  // 2. Webspecifikus („Tipp az ábrák böngészéséhez”) callout eltávolítása, és a szkriptnév/domain szövegek semlegesítése
  document.querySelectorAll('.callout').forEach((c) => {
    const t = c.querySelector('.callout-title');
    if (t && t.textContent.includes('Tipp az ábrák böngészéséhez')) {
      c.remove();
    }
  });

  // 3. VIII. fejezet átalakítása teljes, nyomtatható jegyzőkönyvi adattárrá (mind a 126 ülés + összes napirendi pont)
  const kereso = document.getElementById('kereso');
  if (kereso) {
    const chNum = kereso.querySelector('.chapter-number');
    if (chNum) chNum.textContent = 'VIII. fejezet · Teljes jegyzőkönyvi adattár (2010–2012)';
    const h2 = kereso.querySelector('h2');
    if (h2) h2.textContent = 'A 126 kormányülés és az összes tárgyalt napirendi blokk tételes jegyzéke';
    const p = kereso.querySelector('.prose-block p');
    if (p) {
      p.innerHTML =
        'Az alábbi melléklet időrendben tartalmazza mind a <strong>126 feldolgozott kormányülés</strong> főbb paramétereit ' +
        '(időpont, oldalszám, időtartam, jelen lévő és távol maradó miniszterek száma, becsült személyi bérköltség), ' +
        'valamint az üléseken tárgyalt összes napirendi előterjesztést szakterületi és döntéstípus-besorolással.';
    }

    const esc = (s) =>
      String(s == null ? '' : s)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');

    const listEl = document.getElementById('explorer-meetings-list');
    const sumEl = document.getElementById('explorer-results-summary');
    const totalItems = allMeetings.reduce((acc, m) => acc + ((m.items && m.items.length) || 0), 0);
    if (sumEl) {
      sumEl.innerHTML =
        'Teljes jegyzék: <strong>' + allMeetings.length + ' kormányülés</strong> · <strong>' +
        totalItems.toLocaleString('hu-HU', { useGrouping: 'always' }).replace(/\u00a0/g, ' ') +
        ' strukturált napirendi blokk</strong>';
    }
    if (listEl) {
      listEl.innerHTML = allMeetings
        .map((m) => {
          const durText = m.duration_hours
            ? m.duration_hours < 1
              ? Math.round(m.duration_hours * 60) + ' perc'
              : m.duration_hours.toFixed(1).replace('.', ',') + ' óra'
            : 'n.a.';
          const clockSpan = m.start_clock && m.end_clock ? ' (' + esc(m.start_clock) + '–' + esc(m.end_clock) + ')' : '';
          const costText = m.employer_cost_huf
            ? m.employer_cost_huf >= 1000000
              ? (m.employer_cost_huf / 1000000).toFixed(2).replace('.', ',') + ' M Ft'
              : Math.round(m.employer_cost_huf / 1000) + ' eFt'
            : 'n.a.';
          const minAtt =
            m.ministers_present != null
              ? m.ministers_present + ' jelen' + (m.ministers_absent ? ', ' + m.ministers_absent + ' távol' : ' (hiánytalan)')
              : 'n.a.';
          const items = (m.items || [])
            .map((it) => {
              const mins = (it.ministries || []).map((ms) => '<span class="mini-tag ministry-tag">' + esc(ms) + '</span>').join('');
              return (
                '<li class="agenda-li">' +
                '<div class="agenda-li-title">' + esc(it.title) + '</div>' +
                '<div class="agenda-li-tags">' +
                mins +
                '<span class="mini-tag">' + esc(it.domain || '') + '</span>' +
                '<span class="mini-tag">' + esc(it.decision || '') + '</span>' +
                '</div></li>'
              );
            })
            .join('');
          return (
            '<article class="meeting-card open print-meeting-card">' +
            '<div class="print-meeting-head">' +
            '<div><strong>#' + m.id + ' · ' + esc(m.date_label) + '</strong> — ' + esc(m.title) + '</div>' +
            '<div class="print-meeting-meta">' +
            m.pages + ' oldal · ' + m.topics_count + ' téma · Időtartam: ' + durText + clockSpan +
            ' · Miniszterek: ' + minAtt + ' · Becsült bérköltség: ' + costText +
            '</div></div>' +
            '<div class="meeting-details" style="display:block;">' +
            '<ul class="agenda-items-ul">' + items + '</ul>' +
            '</div></article>'
          );
        })
        .join('');
    }
  }

  // 4. Minden görgethető táblázat teljes kinyitása, hogy egyetlen sor se maradjon rejtve
  document.querySelectorAll('.directory-table-scroll').forEach((el) => {
    el.style.maxHeight = 'none';
    el.style.overflow = 'visible';
  });

  // 5. Minden <a> címke átalakítása sima <span>-né (nulla kattintható URL-annotáció a PDF-ben)
  document.querySelectorAll('a').forEach((a) => {
    const span = document.createElement('span');
    span.className = a.className;
    span.innerHTML = a.innerHTML;
    a.replaceWith(span);
  });

  // 6. Szöveges domain- és fájlnév-hivatkozások semlegesítése a látható szövegben
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const textNodes = [];
  while (walker.nextNode()) textNodes.push(walker.currentNode);
  textNodes.forEach((node) => {
    let v = node.nodeValue;
    if (!v) return;
    v = v.replace(/Ez a szekció csak az\s*$/i, 'A fejezet az ');
    v = v.replace(/^\s*nézetben látható\.\s*/i, 'alapján készült. ');
    v = v.replace(/A\s*kormany\.hu\s*felületén/gi, 'A hivatalos kormányzati felületen');
    v = v.replace(/kormany\.hu/gi, 'hivatalos kormányzati archívum');
    v = v.replace(/Az összevetést a[\s\S]*?szkript készíti\./gi, '');
    v = v.replace(/elemzes\/build_ai_changes_report\.py/g, 'az automatikus összevető eljárás');
    node.nodeValue = v;
  });
  document.querySelectorAll('code').forEach((c) => {
    if (/kormany\.hu/i.test(c.textContent)) {
      c.replaceWith(document.createTextNode('hivatalos kormányzati'));
    } else if (/build_ai_changes_report/i.test(c.textContent)) {
      const parentP = c.closest('p');
      c.remove();
      if (parentP) {
        parentP.innerHTML = parentP.innerHTML.replace(/Az összevetést a\s*szkript készíti\./g, '').trim();
      }
    }
  });

  // 7. Dokumentumcím kiürítése (hogy a böngésző se tegyen Title metaadatot)
  document.title = '';

  // 8. Nyomdai (A4) stíluslap beszúrása
  const style = document.createElement('style');
  style.textContent = `
    @page {
      size: A4 portrait;
      margin: 15mm 14mm 17mm 14mm;
    }
    html, body {
      background: #ffffff !important;
      color: #0f172a !important;
      font-size: 10pt !important;
      -webkit-print-color-adjust: exact !important;
      print-color-adjust: exact !important;
    }
    .hero {
      padding: 2rem 1.8rem 1.8rem !important;
      border-radius: 10px !important;
      margin-bottom: 1.4rem !important;
      break-inside: avoid;
    }
    .hero h1 {
      font-size: 1.85rem !important;
      line-height: 1.18 !important;
    }
    .hero-lead {
      font-size: 0.96rem !important;
    }
    .kpi-strip {
      grid-template-columns: repeat(4, minmax(0, 1fr)) !important;
      gap: 0.65rem !important;
    }
    .kpi-value {
      font-size: 1.35rem !important;
    }
    .main-content {
      max-width: 100% !important;
      padding: 0 !important;
    }
    .chapter {
      padding: 1.2rem 0 !important;
      page-break-before: always;
      break-before: page;
    }
    .chapter:first-of-type {
      page-break-before: auto;
      break-before: auto;
    }
    h2, h3, h4 {
      break-after: avoid;
      page-break-after: avoid;
    }
    .figure-card {
      break-inside: avoid;
      page-break-inside: avoid;
      margin: 1rem 0 !important;
      box-shadow: none !important;
    }
    .figure-img-wrap img {
      max-height: 210mm !important;
      width: 100% !important;
      height: auto !important;
      object-fit: contain !important;
    }
    .callout, .ai-kpi-card {
      break-inside: avoid;
      page-break-inside: avoid;
    }
    .directory-box, .explorer-box {
      box-shadow: none !important;
      overflow: visible !important;
    }
    .data-table {
      font-size: 8.2pt !important;
      width: 100% !important;
    }
    .data-table thead {
      display: table-header-group;
    }
    .data-table tr {
      break-inside: avoid;
      page-break-inside: avoid;
    }
    .data-table th, .data-table td {
      padding: 0.32rem 0.42rem !important;
    }
    .ai-kpi-grid {
      grid-template-columns: repeat(5, minmax(0, 1fr)) !important;
      gap: 0.5rem !important;
    }
    .ai-kpi-value {
      font-size: 1.02rem !important;
    }
    .ai-two-col {
      grid-template-columns: 1fr !important;
      gap: 0.9rem !important;
    }
    .print-meeting-card {
      border: 1px solid #cbd5e1;
      border-radius: 6px;
      margin-bottom: 0.65rem;
      background: #ffffff;
    }
    .print-meeting-head {
      padding: 0.5rem 0.75rem;
      background: #f8fafc;
      border-bottom: 1px solid #e2e8f0;
      font-size: 8.8pt;
      break-after: avoid;
    }
    .print-meeting-meta {
      font-size: 7.9pt;
      color: #475569;
      margin-top: 0.15rem;
    }
    .agenda-li {
      padding: 0.32rem 0.55rem !important;
      font-size: 8pt !important;
      break-inside: avoid;
      page-break-inside: avoid;
    }
  `;
  document.head.appendChild(style);
}
"""


def scrub_and_number_pdf(raw_pdf: Path, final_pdf: Path) -> int:
    """Oldalszámozás (semleges lábléc) + teljes metaadat- és link-törlés."""
    doc = pymupdf.open(str(raw_pdf))
    total_pages = len(doc)
    ttf_path = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"

    for idx, page in enumerate(doc, start=1):
        # Minden esetleges URI / Launch / GoToR link-annotáció törlése
        for link in list(page.get_links()):
            if link.get("kind") in (pymupdf.LINK_URI, pymupdf.LINK_LAUNCH, pymupdf.LINK_GOTOR, pymupdf.LINK_NAMED):
                page.delete_link(link)

        # Finom, teljesen anonim oldalszámozás a láblécben (az 1. címlap után)
        if idx >= 2:
            rect = page.rect
            footer_rect = pymupdf.Rect(39.7, rect.height - 28, rect.width - 39.7, rect.height - 12)
            page.insert_textbox(
                footer_rect,
                f"Magyar kormányülések összefoglalóinak elemzése (2010–2012)   ·   {idx} / {total_pages}",
                fontsize=7.8,
                fontname="libsans",
                fontfile=ttf_path,
                color=(0.40, 0.45, 0.53),
                align=pymupdf.TEXT_ALIGN_RIGHT,
            )

    # Összes klasszikus PDF Info-metaadat kiürítése
    doc.set_metadata({
        "format": "",
        "title": "",
        "author": "",
        "subject": "",
        "keywords": "",
        "creator": "",
        "producer": "",
        "creationDate": "",
        "modDate": "",
        "trapped": "",
        "encryption": None,
    })
    # XMP XML metaadat-stream törlése
    doc.del_xml_metadata()

    tmp_clean = final_pdf.with_suffix(".clean_tmp.pdf")
    doc.save(
        str(tmp_clean),
        garbage=4,
        clean=True,
        deflate=True,
        no_new_id=False,
    )
    doc.close()

    doc2 = pymupdf.open(str(tmp_clean))
    for xref in range(1, doc2.xref_length()):
        try:
            obj_str = doc2.xref_object(xref, compressed=False)
        except Exception:
            continue
        if any(k in obj_str for k in ("/Producer", "/Creator", "/Author", "/CreationDate", "/ModDate", "/Title", "/Subject", "/Keywords")):
            for key in ("Producer", "Creator", "Author", "CreationDate", "ModDate", "Title", "Subject", "Keywords"):
                try:
                    doc2.xref_set_key(xref, key, "null")
                except Exception:
                    pass

    doc2.save(str(final_pdf), garbage=4, deflate=True)
    doc2.close()
    tmp_clean.unlink(missing_ok=True)
    return total_pages


def verify_anonymity(pdf_path: Path) -> dict:
    """Ellenőrzi a szöveget, a linkeket, a metaadatokat és a nyers bájtokat."""
    doc = pymupdf.open(str(pdf_path))
    raw_meta = doc.metadata or {}
    # A 'format' (pl. 'PDF 1.4') pusztán a PDF-szabvány fejlécverziója (%PDF-1.4), nem metaadat
    meta = {k: v for k, v in raw_meta.items() if k != "format" and v}
    ext_links = []
    text_hits = []

    for pno, page in enumerate(doc, start=1):
        for lnk in page.get_links():
            if lnk.get("uri"):
                ext_links.append((pno, lnk.get("uri")))
        txt = page.get_text("text")
        for pat in FORBIDDEN_PATTERNS:
            m = re.search(pat, txt, flags=re.IGNORECASE)
            if m:
                text_hits.append((pno, pat, m.group(0)))

    pages = len(doc)
    doc.close()

    raw = pdf_path.read_bytes()
    raw_hits = []
    for needle in (b"github", b"bboti", b"antigravity", b"jetski", b"devbox", b"localhost", b"127.0.0.1", b"Chromium", b"Skia", b"PyMuPDF", b"MuPDF"):
        if re.search(re.escape(needle), raw, flags=re.IGNORECASE):
            raw_hits.append(needle.decode("ascii", errors="ignore"))

    return {
        "pages": pages,
        "size_mb": round(len(raw) / (1024 * 1024), 2),
        "metadata": {k: v for k, v in meta.items() if v},
        "external_links": ext_links,
        "forbidden_text_hits": text_hits,
        "raw_binary_hits": raw_hits,
    }


def build_pdf(out_path: Path, edition: str = "v2") -> dict:
    import json

    meetings_file = DOCS_DIR / ("data_v2" if edition == "v2" else "data") / "meetings_explorer.json"
    all_meetings = json.loads(meetings_file.read_text(encoding="utf-8"))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    raw_tmp = out_path.with_suffix(".raw_tmp.pdf")

    with serve_docs(DOCS_DIR) as base_url:
        target_url = f"{base_url}/index.html" + ("?ocr=v2" if edition == "v2" else "")
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--disable-dev-shm-usage"])
            context = browser.new_context(viewport={"width": 1240, "height": 1754}, locale="hu-HU")

            # Külső hálózati kérések (pl. Google Fonts) blokkolása vagy engedélyezése helyi renderhez:
            # A betűtípusok betölthetnek megjelenítéskor, de URL nem kerül a PDF-be; ha offline a gép, se akadjon el.
            page = context.new_page()
            page.goto(target_url, wait_until="networkidle", timeout=60000)

            # Biztosítjuk, hogy az összes aszinkron JSON és minden kép betöltött
            if edition == "v2":
                page.wait_for_function(
                    "() => document.querySelectorAll('#ai-kpi-tbody tr').length >= 15 && "
                    "document.querySelectorAll('#who-table-tbody tr').length >= 100 && "
                    "document.querySelectorAll('#places-table-tbody tr').length >= 80 && "
                    "document.querySelectorAll('#countries-table-tbody tr').length >= 40",
                    timeout=30000,
                )
            else:
                page.wait_for_function(
                    "() => document.querySelectorAll('#who-table-tbody tr').length >= 100",
                    timeout=30000,
                )

            # Lazy-load képek kényszerített azonnali betöltése
            page.evaluate("""() => {
              document.querySelectorAll('img').forEach(img => { img.loading = 'eager'; });
            }""")
            page.wait_for_function(
                """() => Array.from(document.querySelectorAll('.figure-card img'))
                  .filter(img => img.offsetParent !== null)
                  .every(img => img.complete && img.naturalWidth > 0)""",
                timeout=30000,
            )

            # DOM átalakítása anonim nyomdai riporttá
            page.evaluate(PRINT_DOM_PREP_JS, all_meetings)
            page.wait_for_timeout(400)

            page.pdf(
                path=str(raw_tmp),
                format="A4",
                print_background=True,
                display_header_footer=False,
                prefer_css_page_size=True,
            )
            browser.close()

    scrub_and_number_pdf(raw_tmp, out_path)
    raw_tmp.unlink(missing_ok=True)

    _strip_binary_producer_markers(out_path)
    report = verify_anonymity(out_path)
    return report


def _strip_binary_producer_markers(pdf_path: Path) -> None:
    """Eltávolít minden PDF-motorra utaló stringet (pl. MuPDF / PyMuPDF / Skia / Chromium)."""
    data = pdf_path.read_bytes()
    # Az xref pozíciók megőrzése érdekében pontosan azonos bájthosszúságú szóközökre cseréljük
    for token in (b"PyMuPDF", b"MuPDF", b"Chromium", b"Skia/PDF"):
        data = re.sub(
            re.escape(token),
            lambda m: b" " * len(m.group(0)),
            data,
            flags=re.IGNORECASE,
        )
    # /Producer (...) és /Creator (...) értékek kiürítése azonos bájthosszon
    for key in (b"/Producer", b"/Creator", b"/Author", b"/Title", b"/Subject", b"/Keywords", b"/CreationDate", b"/ModDate"):
        pattern = key + rb"\s*\([^)]*\)"
        data = re.sub(pattern, lambda m: b" " * len(m.group(0)), data)
    # A PDF Trailer /ID [ <...> <...> ] véletlen/útvonal-alapú azonosítójának nullázása azonos bájthosszon
    data = re.sub(
        rb"(/ID\s*\[\s*<)([0-9A-Fa-f]+)(>\s*<)([0-9A-Fa-f]+)(>\s*\])",
        lambda m: m.group(1) + (b"0" * len(m.group(2))) + m.group(3) + (b"0" * len(m.group(4))) + m.group(5),
        data,
    )
    pdf_path.write_bytes(data)


def main() -> None:
    ap = argparse.ArgumentParser(description="Teljes, anonim PDF-riport generálása")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Kimeneti PDF fájl elérési útja")
    ap.add_argument("--edition", choices=("v1", "v2"), default="v2", help="OCR-kiadás (alapértelmezett: v2)")
    args = ap.parse_args()

    rep = build_pdf(args.out, edition=args.edition)
    print(f"PDF elkészült: {args.out}")
    print(f"  Oldalszám: {rep['pages']} oldal | Méret: {rep['size_mb']} MB")
    print(f"  Metaadatok: {rep['metadata']}")
    print(f"  Külső linkek száma: {len(rep['external_links'])}")
    print(f"  Tiltott szöveges találatok: {rep['forbidden_text_hits']}")
    print(f"  Nyers bináris ujjlenyomat-találatok: {rep['raw_binary_hits']}")
    if rep["external_links"] or rep["forbidden_text_hits"] or rep["raw_binary_hits"] or rep["metadata"]:
        raise SystemExit("HIBA: A PDF anonimitási ellenőrzése nem ment át maradéktalanul!")


if __name__ == "__main__":
    main()
