#!/usr/bin/env python3
"""
Összeállítja a GitHub Pages weboldalhoz ('docs/') szükséges statikus adatfájlt
(docs/data/meetings_explorer.json) és átmásolja az összes elkészült R (ggplot2)
PNG, SVG és CSV fájlt a docs/assets/ mappába.
"""

from __future__ import annotations

import csv
import gzip
import json
import re
import shutil
from pathlib import Path

from elemzes.extract_deep_analytics import (
    MINISTRY_SHORT,
    ROLE_TO_MINISTRY,
    classify_decision,
    classify_domain,
    extract_block_roles,
    split_into_agenda_blocks,
)

REPO_DIR = Path(__file__).resolve().parent.parent
ELEMZES_DIR = REPO_DIR / "elemzes"
DOCS_DIR = REPO_DIR / "docs"
ASSETS_DIR = DOCS_DIR / "assets"
DATA_OUT_DIR = DOCS_DIR / "data"
FULL_OCR_GZ = REPO_DIR / "data" / "kormanyulesek_2010_2012_full_ocr.json.gz"
SCRATCH_MANIFEST = REPO_DIR / "data" / "manifest.json"


def clean_item_title(block_text: str) -> str:
    lines = [ln.strip() for ln in block_text.splitlines() if ln.strip()]
    title_parts: list[str] = []
    for ln in lines[:4]:
        if re.match(r"^[EF]l[őöoŐÖO0óÓűú]?terjeszt[őöoŐÖO0óÓ](?!\s*[eé]s)", ln, re.I):
            break
        if re.match(r"^A\s+Korm[áa]ny\b", ln, re.I):
            break
        title_parts.append(ln)
    raw = " ".join(title_parts).strip()
    raw = re.sub(r"\s+", " ", raw)
    return raw[:220] if raw else "Napirendi pont / tájékoztató"


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    DATA_OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Ábrák és CSV-k másolása a docs/assets/ alá
    copied = 0
    for ext in ("*.png", "*.svg", "*.csv"):
        for src in sorted(ELEMZES_DIR.glob(ext)):
            shutil.copy2(src, ASSETS_DIR / src.name)
            copied += 1
    print(f"[*] Átmásolva {copied} statikus fájl (PNG, SVG, CSV) ide: {ASSETS_DIR}")

    # 2. Eredeti kormany.hu PDF linkek betöltése
    pdf_urls_by_key: dict[tuple[str, str], list[str]] = {}
    if SCRATCH_MANIFEST.exists():
        for item in json.loads(SCRATCH_MANIFEST.read_text(encoding="utf-8")):
            key = (str(item["year"]), str(item["date_label"]))
            pdf_urls_by_key.setdefault(key, []).append(item["pdf_url"])

    dur_by_idx: dict[int, dict] = {}
    with (ELEMZES_DIR / "stat_2b_jelenlet_idotartam.csv").open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            dur_by_idx[int(r["meeting_index"])] = r

    cost_by_idx: dict[int, dict] = {}
    cost_csv = ELEMZES_DIR / "stat_4c_ules_koltseg.csv"
    if cost_csv.exists():
        with cost_csv.open("r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                cost_by_idx[int(r["meeting_index"])] = r

    temak_by_key: dict[tuple[int, str, str], int] = {}
    with (ELEMZES_DIR / "kormanyulesek_2010_2012_temak.csv").open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            temak_by_key[(int(r["year"]), r["date_label"], r["title"])] = int(r["topics_count"])

    with gzip.open(FULL_OCR_GZ, "rt", encoding="utf-8") as f:
        meetings = json.load(f)

    used_url_idx: dict[tuple[str, str], int] = {}

    explorer_meetings: list[dict] = []
    for idx, m in enumerate(meetings, start=1):
        yr = int(m["year"])
        dl = m["date_label"]
        ukey = (str(yr), dl)
        urls = pdf_urls_by_key.get(ukey, [])
        u_i = used_url_idx.get(ukey, 0)
        pdf_url = urls[u_i] if u_i < len(urls) else (urls[0] if urls else "")
        used_url_idx[ukey] = u_i + 1

        d_info = dur_by_idx.get(idx, {})
        c_info = cost_by_idx.get(idx, {})
        t_cnt = temak_by_key.get((yr, dl, m["title"]), int(d_info.get("topics_count", 0) or 0))

        blocks = split_into_agenda_blocks(m)
        items_out: list[dict] = []
        meeting_ministries: set[str] = set()

        for b in blocks:
            roles = extract_block_roles(b)
            mins = []
            for r in roles:
                ms = MINISTRY_SHORT.get(ROLE_TO_MINISTRY.get(r, ""), "")
                if ms and ms not in mins:
                    mins.append(ms)
                    meeting_ministries.add(ms)
            dom = classify_domain(b, roles)
            dec = classify_decision(b)
            items_out.append(
                {
                    "title": clean_item_title(b),
                    "ministries": mins,
                    "domain": dom,
                    "decision": dec,
                }
            )

        meas_dur = c_info.get("measured_duration") == "True"
        dur_hrs = (
            float(c_info["duration_hours"])
            if meas_dur and c_info.get("duration_hours")
            else (float(d_info["duration_hours"]) if d_info.get("duration_hours") else None)
        )
        att_total = (
            int(c_info["ministers_present"]) + int(c_info["non_ministers_cover"])
            if c_info.get("ministers_present")
            else int(d_info.get("attendees_count", 0) or 0)
        )

        explorer_meetings.append(
            {
                "id": idx,
                "year": yr,
                "date": m["start_date"],
                "date_label": dl,
                "title": m["title"],
                "pdf_url": pdf_url,
                "pages": len(m["pages"]),
                "topics_count": t_cnt,
                "duration_hours": dur_hrs,
                "start_clock": c_info.get("start_clock", ""),
                "end_clock": c_info.get("end_clock", ""),
                "attendees": att_total,
                "ministers_present": int(c_info["ministers_present"]) if c_info.get("ministers_present") else None,
                "ministers_absent": int(c_info["ministers_absent"]) if c_info.get("ministers_absent") else None,
                "employer_cost_huf": int(c_info["all_employer_huf"]) if c_info.get("all_employer_huf") else None,
                "ministries": sorted(meeting_ministries),
                "items": items_out,
            }
        )

    out_json = DATA_OUT_DIR / "meetings_explorer.json"
    out_json.write_text(
        json.dumps(explorer_meetings, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    size_kb = out_json.stat().st_size / 1024
    print(f"[✓] Explorer JSON mentve: {out_json} ({size_kb:.1f} KB, {len(explorer_meetings)} ülés)")


if __name__ == "__main__":
    main()
