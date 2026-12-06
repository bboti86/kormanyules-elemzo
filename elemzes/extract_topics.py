#!/usr/bin/env python3
"""
Kinyeri az összes (2010–2012) kormányülési összefoglaló PDF-ből az ülések dátumát,
terjedelmét és a tárgyalt napirendi pontok / témák számát magyar nyelvű OCR (Tesseract)
segítségével.
"""

from __future__ import annotations

import concurrent.futures
import csv
import json
import os
import re
import subprocess
import tempfile
import time
import gzip
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image

from elemzes.ocr_edition import get_edition_paths

EDITION, EDITION_CORPUS_GZ, ELEMZES_OUT_DIR, _, _, _ = get_edition_paths()

REPO_DIR = Path(__file__).resolve().parent.parent
PDF_DIR = REPO_DIR / "letoltott_pdfek"
OUT_CSV = ELEMZES_OUT_DIR / "kormanyulesek_2010_2012_temak.csv"
CACHE_JSON = Path(
    os.environ.get(
        "OCR_CACHE_PATH",
        str(Path(__file__).resolve().parent / "ocr_margin_cache.json"),
    )
)


def compact_strip(a: np.ndarray) -> np.ndarray | None:
    """Eltávolítja az üres fehér vízszintes sávokat az OCR gyorsításához."""
    has_ink = (a < 105).sum(axis=1) >= 2
    if not has_ink.any():
        return None
    idx = np.where(has_ink)[0]
    keep = np.zeros(len(a), dtype=bool)
    for delta in range(-4, 5):
        keep[np.clip(idx + delta, 0, len(a) - 1)] = True

    blocks: list[np.ndarray] = []
    in_run = False
    start = 0
    spacer = np.full((7, a.shape[1]), 255, dtype=np.uint8)
    for r in range(len(a)):
        if keep[r] and not in_run:
            start = r
            in_run = True
        elif not keep[r] and in_run:
            blocks.append(a[start:r])
            blocks.append(spacer)
            in_run = False
    if in_run:
        blocks.append(a[start:])
    return np.vstack([spacer] + blocks + [spacer])


def ocr_year_slice(task: tuple[str, str, list[dict]]) -> list[dict]:
    """Egy adott szelet (év vagy ülés-csoport) oldalainak kötegelt OCR-je."""
    worker_id, pdf_path, meetings = task
    doc = pymupdf.open(pdf_path)
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}

    with tempfile.TemporaryDirectory(prefix=f"ocr_{worker_id}_") as tmp:
        img_paths: list[str] = []
        img_owner: list[tuple[int, int]] = []  # (meeting_idx, page_num)

        for m_idx, m in enumerate(meetings):
            p_start = m["start_page"]  # 0-indexed; p_start is cover page
            p_end = m["end_page"]      # exclusive
            content_pages = 0
            for pno in range(p_start + 1, p_end):
                px = doc[pno].get_pixmap(dpi=96, colorspace=pymupdf.csGRAY)
                arr = np.frombuffer(px.samples, dtype=np.uint8).reshape(px.height, px.width)
                if (arr < 200).mean() < 0.003:
                    continue
                content_pages += 1
                # Bal oldali sáv (ahol minden sorszám, alcím és 'Előterjesztő:' szerepel)
                strip = arr[:, int(px.width * 0.065) : int(px.width * 0.36)]
                comp = compact_strip(strip)
                if comp is None:
                    continue
                pth = os.path.join(tmp, f"m{m_idx:03d}_p{pno:04d}.bmp")
                Image.fromarray(comp).save(pth)
                img_paths.append(pth)
                img_owner.append((m_idx, pno))
            m["content_pages"] = content_pages
            m["ocr_pages"] = []

        if img_paths:
            lst_path = os.path.join(tmp, "images.txt")
            with open(lst_path, "w", encoding="utf-8") as f:
                f.write("\n".join(img_paths))
            out_base = os.path.join(tmp, "ocr_out")
            subprocess.run(
                ["tesseract", lst_path, out_base, "-l", "hun", "--psm", "6"],
                capture_output=True,
                check=True,
                env=env,
            )
            raw_txt = Path(out_base + ".txt").read_text(encoding="utf-8", errors="replace")
            page_texts = raw_txt.split("\x0c")
            for (m_idx, pno), ptxt in zip(img_owner, page_texts):
                meetings[m_idx]["ocr_pages"].append({"page": pno, "text": ptxt})

    return meetings


def longest_agenda_chain(nums: list[int]) -> list[int]:
    """
    Megkeresi a leghosszabb szigorúan növekvő, ésszerű lépésközű (<= 5) napirendi
    sorszámláncot (1..N), kiszűrve az esetleges OCR-zajból származó kiugró számokat.
    """
    if not nums:
        return []
    n = len(nums)
    best_len = [1] * n
    prev_idx = [-1] * n

    for i in range(n):
        val_i = nums[i]
        # Az első elem lehetőleg kis számmal (1..4) induljon
        if val_i > 5:
            best_len[i] = -1000
        for j in range(i):
            if best_len[j] < 0:
                continue
            diff = val_i - nums[j]
            if 1 <= diff <= 5:
                cand = best_len[j] + 1
                if cand > best_len[i]:
                    best_len[i] = cand
                    prev_idx[i] = j

    end_i = max(range(n), key=lambda k: (best_len[k], nums[k] if best_len[k] > 0 else -1))
    if best_len[end_i] <= 0:
        small = [x for x in nums if 1 <= x <= 4]
        return [max(small)] if small else []

    chain: list[int] = []
    cur = end_i
    while cur != -1:
        chain.append(nums[cur])
        cur = prev_idx[cur]
    chain.reverse()
    return chain


MAIN_ITEM_RE = re.compile(r"^(\d{1,2})\.\s*(.*)$")
SUB_LOWER_RE = re.compile(r"^([a-h])\)\s+(.*)$")
SUB_UPPER_RE = re.compile(r"^([A-F])[)\.]\s+(.*)$")
ELOTERJESZTO_RE = re.compile(r"El[őöoŐÖO]terjeszt[őöoŐÖO]\s*[:;]", re.IGNORECASE)
KULONFELEK_RE = re.compile(r"K[üuű]l[öoő]nf[ée]l[ée]k", re.IGNORECASE)


def count_meeting_topics(m: dict) -> dict:
    full_text = "\n".join(p["text"] for p in m["ocr_pages"])
    lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]

    raw_nums: list[int] = []
    kulonfelek_numbered: set[int] = set()
    lower_subs: list[str] = []
    upper_subs: list[str] = []
    eloterjeszto_count = 0

    for idx, ln in enumerate(lines):
        if ELOTERJESZTO_RE.search(ln):
            eloterjeszto_count += 1

        m_main = MAIN_ITEM_RE.match(ln)
        if m_main:
            num = int(m_main.group(1))
            rest = m_main.group(2).strip()
            if 1 <= num <= 60:
                # Kizárjuk a döntési alpontokat (pl. "1. A tanulás...", ha kisbetűvel indul és nincs mögötte Előterjesztő)
                # De megtartjuk, ha nagybetűvel indul, üres ("7."), vagy a következő 3 sorban ott az Előterjesztő / a)
                window = " ".join(lines[idx : idx + 4])
                is_agenda_like = (
                    rest == ""
                    or (rest[0].isupper() and not rest.startswith(("A tanulás", "A Kormány célja")))
                    or bool(ELOTERJESZTO_RE.search(window))
                    or any(
                         re.match(r"^[a-d]\)", lines[k])
                        for k in range(idx + 1, min(len(lines), idx + 3))
                    )
                )
                if is_agenda_like:
                    raw_nums.append(num)
                    if KULONFELEK_RE.search(rest):
                        kulonfelek_numbered.add(num)

        m_sub = SUB_LOWER_RE.match(ln)
        if m_sub:
            letter = m_sub.group(1)
            rest = m_sub.group(2)
            # Valódi napirendi alpont nagybetűvel indul (pl. Előterjesztés, Jelentés, Tájékoztató)
            if rest and rest[0].isupper():
                lower_subs.append(letter)

        m_up = SUB_UPPER_RE.match(ln)
        if m_up:
            rest = m_up.group(2)
            # Ne keverjük össze az OCR-hibás "A. Kormány az előterjesztést..." sorral!
            if rest and rest[0].isupper() and not re.match(r"^Korm[áa]ny\b", rest):
                upper_subs.append(m_up.group(1))

    chain = longest_agenda_chain(raw_nums)
    max_main = chain[-1] if chain else 0
    # Ha az utolsó sorszám maga a "11. Különfélék" gyűjtőcím, azt nem számoljuk külön főpontnak az A), B) mellett
    effective_main = max_main - (1 if max_main in kulonfelek_numbered else 0)

    # Minden 'a) ... b) ...' csoport 1 főpontot bont K alpontra -> +(K - csoportok_száma) extra téma
    sub_groups = sum(1 for ch in lower_subs if ch == "a")
    extra_lower = max(0, len(lower_subs) - sub_groups)
    extra_upper = len(upper_subs)

    structured_topics = effective_main + extra_lower + extra_upper
    # Az 'Előterjesztő:' sorok száma kiváló alsó korlát, ha az OCR egy sorszámot elrontott volna
    topics = max(structured_topics, eloterjeszto_count)
    if topics == 0 and m["content_pages"] > 0:
        # Rendkívüli / formális előterjesztés nélküli ülés (legalább 1 napirendi téma)
        topics = 1

    return {
        "max_main": max_main,
        "effective_main": effective_main,
        "lower_subs": len(lower_subs),
        "upper_subs": extra_upper,
        "eloterjeszto_count": eloterjeszto_count,
        "topics": topics,
    }


def parse_start_date(date_label: str) -> tuple[str, str]:
    """'2010-06-06..07' -> ('2010-06-06', '2010-06-07'), '2010-05-31' -> ('2010-05-31', '2010-05-31')"""
    if ".." in date_label:
        left, right = date_label.split("..", 1)
        parts = left.split("-")
        if len(right) <= 2:
            end_date = f"{parts[0]}-{parts[1]}-{int(right):02d}"
        else:
            end_date = f"{parts[0]}-{right}"
        return left, end_date
    return date_label, date_label


def main() -> None:
    t0 = time.time()

    if EDITION == "v2":
        print(f"[*] v2 AI-lektorált korpusz betöltése témakinyeréshez: {EDITION_CORPUS_GZ}")
        with gzip.open(EDITION_CORPUS_GZ, "rt", encoding="utf-8") as gz_f:
            v2_raw = json.load(gz_f)
        all_meetings = []
        for m in v2_raw:
            content_pages = [p for p in m["pages"] if not p.get("is_cover")]
            all_meetings.append(
                {
                    "year": int(m["year"]),
                    "date_label": m["date_label"],
                    "start_date": m["start_date"],
                    "end_date": m["end_date"],
                    "title": m["title"],
                    "content_pages": len(content_pages),
                    "ocr_pages": [{"page": p.get("pdf_page", i), "text": p["text"]} for i, p in enumerate(content_pages)],
                }
            )
    elif CACHE_JSON.exists():
        print(f"[*] Meglévő OCR cache betöltése: {CACHE_JSON}")
        all_meetings = json.loads(CACHE_JSON.read_text(encoding="utf-8"))
    else:
        work_slices: list[tuple[str, str, list[dict]]] = []
        for year in ("2010", "2011", "2012"):
            pdf_path = PDF_DIR / f"{year}_osszes_kormanyules.pdf"
            doc = pymupdf.open(str(pdf_path))
            toc = doc.get_toc()
            year_meetings: list[dict] = []
            for idx, (_, bookmark, p1) in enumerate(toc):
                start_0 = p1 - 1
                end_0 = (toc[idx + 1][2] - 1) if idx + 1 < len(toc) else len(doc)
                if " – " in bookmark:
                    date_label, title = bookmark.split(" – ", 1)
                else:
                    date_label, title = year, bookmark
                start_date, end_date = parse_start_date(date_label.strip())
                year_meetings.append(
                    {
                        "year": int(year),
                        "date_label": date_label.strip(),
                        "start_date": start_date,
                        "end_date": end_date,
                        "title": title.strip(),
                        "start_page": start_0,
                        "end_page": end_0,
                        "total_pdf_pages": end_0 - start_0,
                    }
                )
            # Két részre bontjuk az évet a egyenletes 2-magos terheléselosztásért
            mid = len(year_meetings) // 2
            work_slices.append((f"{year}_a", str(pdf_path), year_meetings[:mid]))
            work_slices.append((f"{year}_b", str(pdf_path), year_meetings[mid:]))

        print(f"[*] OCR indítása 6 szeleten (2 párhuzamos folyamattal)...")
        all_meetings = []
        with concurrent.futures.ProcessPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(ocr_year_slice, sl) for sl in work_slices]
            for fut in futures:
                res = fut.result()
                all_meetings.extend(res)
                print(
                    f"    [✓] Szelet kész: {res[0]['year']} ({res[0]['date_label']} .. {res[-1]['date_label']}) "
                    f"[{time.time() - t0:.1f}s]"
                )

        CACHE_JSON.parent.mkdir(parents=True, exist_ok=True)
        CACHE_JSON.write_text(
            json.dumps(all_meetings, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[*] OCR cache elmentve ({time.time() - t0:.1f}s): {CACHE_JSON}")

    # Napi többszöri ülések megjelölése (pl. délelőtti / délutáni)
    rows: list[dict] = []
    for m in all_meetings:
        stats = count_meeting_topics(m)
        is_multi_day = m["start_date"] != m["end_date"]
        rows.append(
            {
                "year": m["year"],
                "start_date": m["start_date"],
                "end_date": m["end_date"],
                "date_label": m["date_label"],
                "title": m["title"],
                "is_multi_day": is_multi_day,
                "content_pages": m["content_pages"],
                "main_agenda_items": stats["effective_main"],
                "sub_items_extra": max(0, stats["lower_subs"] + stats["upper_subs"]),
                "eloterjeszto_mentions": stats["eloterjeszto_count"],
                "topics_count": stats["topics"],
            }
        )

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"\n[✓] CSV mentve: {OUT_CSV} ({len(rows)} kormányülés)")
    for y in (2010, 2011, 2012):
        yr = [r["topics_count"] for r in rows if r["year"] == y]
        print(
            f"  {y}: {len(yr)} ülés | Összes téma: {sum(yr)} | "
            f"Átlag: {np.mean(yr):.1f} | Medián: {np.median(yr):.1f} | "
            f"Min–Max: {min(yr)}–{max(yr)}"
        )


if __name__ == "__main__":
    main()
