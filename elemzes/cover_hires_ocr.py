"""Nagy felbontású (200 DPI) második OCR-menet a 126 kormányülés címlapjára.

A címlapon található a jelenléti ív ("Jelen voltak:") és a lábjegyzetek
(ülés időtartama, részleges jelenlét / helyettesítés). Az alap OCR-korpusz 98 DPI-vel
készült; a jelenléti ív személyenkénti feldolgozásához egy második, nagyobb
felbontású szövegváltozatot is előállítunk, és a kettőt együtt használjuk.

Kimenet: data/cover_hires_ocr.json  ({meeting_index: szöveg})
Megszakítás után folytatható (oldalanként menti az eredményt).
"""

from __future__ import annotations

import gzip
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image

REPO_DIR = Path(__file__).resolve().parent.parent
PDF_DIR = REPO_DIR / "letoltott_pdfek"
OCR_GZ = REPO_DIR / "data" / "kormanyulesek_2010_2012_full_ocr.json.gz"
OUT = REPO_DIR / "data" / "cover_hires_ocr.json"


def main() -> None:
    meetings = json.loads(gzip.open(OCR_GZ, "rt", encoding="utf-8").read())
    done: dict[str, str] = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    docs: dict[int, pymupdf.Document] = {}
    env = {**os.environ, "OMP_THREAD_LIMIT": "2"}
    for idx, m in enumerate(meetings, start=1):
        key = str(idx)
        if key in done:
            continue
        year = m["year"]
        if year not in docs:
            docs[year] = pymupdf.open(PDF_DIR / f"{year}_osszes_kormanyules.pdf")
        cover = next((p for p in m["pages"] if p.get("is_cover")), m["pages"][0])
        page = docs[year][cover["pdf_page"] - 1]
        px = page.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
        arr = np.frombuffer(px.samples, dtype=np.uint8).reshape(px.height, px.width)
        arr = np.clip((arr.astype(np.float32) - 18.0) * (255.0 / (125.0 - 18.0)), 0, 255).astype(np.uint8)
        with tempfile.TemporaryDirectory() as tmp:
            img = os.path.join(tmp, "c.png")
            Image.fromarray(arr).save(img)
            res = subprocess.run(
                ["tesseract", img, "-", "-l", "hun", "--psm", "6"],
                capture_output=True, text=True, env=env, check=True,
            )
        done[key] = res.stdout
        OUT.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{idx}/{len(meetings)} {m['date_label']}", flush=True)


if __name__ == "__main__":
    main()
