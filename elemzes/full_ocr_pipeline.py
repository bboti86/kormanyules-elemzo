#!/usr/bin/env python3
"""
Teljes oldalas (full-text) magyar OCR pipeline a 2010–2012. évi 126 kormányülési
összefoglalóhoz (1 041 érdemi oldal: 126 címlap + 915 tartalmi oldal).

Főbb lépések:
1. Sima szürkeárnyalatos kontrasztnyújtás ([18..125] -> [0..255]), amely eltünteti vagy
   jelentősen elhalványítja az átlós 'NEM NYILVÁNOS' pecsétet az élsimítás megtartásával.
2. Üres vízszintes fehér sávok tömörítése a gyorsabb LSTM futásért.
3. Finom szemcsézettségű, checkpointolt párhuzamos Tesseract futtatás (2 CPU-mag).
4. Összevont, tömörített korpusz mentése: data/kormanyulesek_2010_2012_full_ocr.json.gz
"""

from __future__ import annotations

import concurrent.futures
import gzip
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image

REPO_DIR = Path(__file__).resolve().parent.parent
PDF_DIR = REPO_DIR / "letoltott_pdfek"
OUT_GZ = REPO_DIR / "data" / "kormanyulesek_2010_2012_full_ocr.json.gz"
CHECKPOINT_DIR = Path(
    os.environ.get(
        "FULL_OCR_CHECKPOINT_DIR",
        str(REPO_DIR / ".ocr_checkpoints"),
    )
)


def parse_start_end_date(date_label: str) -> tuple[str, str]:
    if ".." in date_label:
        left, right = date_label.split("..", 1)
        parts = left.split("-")
        if len(right) <= 2:
            end_date = f"{parts[0]}-{parts[1]}-{int(right):02d}"
        else:
            end_date = f"{parts[0]}-{right}"
        return left, end_date
    return date_label, date_label


def preprocess_page(arr: np.ndarray) -> np.ndarray | None:
    if (arr < 200).mean() < 0.003:
        return None

    stretched = np.clip((arr.astype(np.float32) - 18.0) * (255.0 / (125.0 - 18.0)), 0.0, 255.0).astype(
        np.uint8
    )

    w = stretched.shape[1]
    cropped = stretched[:, int(w * 0.05) : int(w * 0.96)]

    has_ink = (cropped < 165).sum(axis=1) >= 3
    if not has_ink.any():
        return None
    idx = np.where(has_ink)[0]
    keep = np.zeros(len(cropped), dtype=bool)
    for delta in range(-4, 5):
        keep[np.clip(idx + delta, 0, len(cropped) - 1)] = True

    blocks: list[np.ndarray] = []
    in_run = False
    start = 0
    spacer = np.full((8, cropped.shape[1]), 255, dtype=np.uint8)
    for r in range(len(cropped)):
        if keep[r] and not in_run:
            start = r
            in_run = True
        elif not keep[r] and in_run:
            blocks.append(cropped[start:r])
            blocks.append(spacer)
            in_run = False
    if in_run:
        blocks.append(cropped[start:])
    return np.vstack([spacer] + blocks + [spacer])


def process_slice(task: tuple[str, str, list[dict], str]) -> str:
    slice_id, pdf_path, meetings, ckpt_file = task
    ckpt = Path(ckpt_file)
    if ckpt.exists() and ckpt.stat().st_size > 50:
        return f"{slice_id} (cached)"

    t0 = time.time()
    doc = pymupdf.open(pdf_path)
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}

    with tempfile.TemporaryDirectory(prefix=f"full_ocr_{slice_id}_") as tmp:
        img_paths: list[str] = []
        owners: list[tuple[int, int, bool]] = []

        for m_idx, m in enumerate(meetings):
            m["pages"] = []
            for pno in range(m["start_page"], m["end_page"]):
                is_cover = pno == m["start_page"]
                px = doc[pno].get_pixmap(dpi=98, colorspace=pymupdf.csGRAY)
                arr = np.frombuffer(px.samples, dtype=np.uint8).reshape(px.height, px.width)
                pre = preprocess_page(arr)
                if pre is None:
                    continue
                pth = os.path.join(tmp, f"m{m_idx:03d}_p{pno:04d}.bmp")
                Image.fromarray(pre).save(pth)
                img_paths.append(pth)
                owners.append((m_idx, pno, is_cover))

        if img_paths:
            lst_path = os.path.join(tmp, "list.txt")
            with open(lst_path, "w", encoding="utf-8") as f:
                f.write("\n".join(img_paths))
            out_base = os.path.join(tmp, "out")
            subprocess.run(
                ["tesseract", lst_path, out_base, "-l", "hun", "--psm", "6"],
                capture_output=True,
                check=True,
                env=env,
            )
            raw_txt = Path(out_base + ".txt").read_text(encoding="utf-8", errors="replace")
            page_texts = raw_txt.split("\x0c")
            for (m_idx, pno, is_cover), ptxt in zip(owners, page_texts):
                meetings[m_idx]["pages"].append(
                    {
                        "pdf_page": pno + 1,
                        "is_cover": is_cover,
                        "text": ptxt.strip(),
                    }
                )

    ckpt.parent.mkdir(parents=True, exist_ok=True)
    tmp_ckpt = ckpt.with_suffix(".json.part")
    tmp_ckpt.write_text(json.dumps(meetings, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_ckpt.replace(ckpt)
    dt = time.time() - t0
    return f"{slice_id}: {len(meetings)} ülés, {len(img_paths)} oldal kész ({dt:.1f}s)"


def main() -> None:
    t0 = time.time()
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)

    tasks: list[tuple[str, str, list[dict], str]] = []
    slice_ckpts: list[Path] = []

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
            start_date, end_date = parse_start_end_date(date_label.strip())
            year_meetings.append(
                {
                    "year": int(year),
                    "date_label": date_label.strip(),
                    "start_date": start_date,
                    "end_date": end_date,
                    "title": title.strip(),
                    "start_page": start_0,
                    "end_page": end_0,
                }
            )

        # Megőrizzük a korábbi 4-es osztás már elkészült checkpointjait, a hiányzókat 2 félre bontjuk
        n_chunks = 4
        chunk_size = (len(year_meetings) + n_chunks - 1) // n_chunks
        for c_i in range(n_chunks):
            sub = year_meetings[c_i * chunk_size : (c_i + 1) * chunk_size]
            if not sub:
                continue
            legacy_id = f"{year}_part{c_i + 1}"
            legacy_ckpt = CHECKPOINT_DIR / f"{legacy_id}.json"
            if legacy_ckpt.exists() and legacy_ckpt.stat().st_size > 50:
                slice_ckpts.append(legacy_ckpt)
                tasks.append((legacy_id, str(pdf_path), sub, str(legacy_ckpt)))
            else:
                half = (len(sub) + 1) // 2
                for suf, sub_half in (("a", sub[:half]), ("b", sub[half:])):
                    if not sub_half:
                        continue
                    sub_id = f"{legacy_id}{suf}"
                    sub_ckpt = CHECKPOINT_DIR / f"{sub_id}.json"
                    if sub_ckpt.exists() and sub_ckpt.stat().st_size > 50:
                        slice_ckpts.append(sub_ckpt)
                        tasks.append((sub_id, str(pdf_path), sub_half, str(sub_ckpt)))
                    else:
                        q = (len(sub_half) + 1) // 2
                        for qsuf, qpart in (("1", sub_half[:q]), ("2", sub_half[q:])):
                            if not qpart:
                                continue
                            qid = f"{sub_id}_{qsuf}"
                            qckpt = CHECKPOINT_DIR / f"{qid}.json"
                            slice_ckpts.append(qckpt)
                            tasks.append((qid, str(pdf_path), qpart, str(qckpt)))

    print(f"[*] Teljes szöveges OCR folytatása ({len(tasks)} szelet, 2 párhuzamos magon)...")
    with concurrent.futures.ProcessPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(process_slice, t) for t in tasks]
        done_n = 0
        for fut in concurrent.futures.as_completed(futs):
            done_n += 1
            msg = fut.result()
            print(f"  [{done_n:2d}/{len(tasks)}] {msg}  [össz: {time.time() - t0:.1f}s]")

    all_meetings: list[dict] = []
    for ckpt_file in slice_ckpts:
        all_meetings.extend(json.loads(ckpt_file.read_text(encoding="utf-8")))

    all_meetings.sort(key=lambda m: (m["year"], m["start_date"], m["start_page"]))

    OUT_GZ.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUT_GZ, "wt", encoding="utf-8") as gz:
        json.dump(all_meetings, gz, ensure_ascii=False, indent=2)

    total_pages = sum(len(m["pages"]) for m in all_meetings)
    total_chars = sum(len(p["text"]) for m in all_meetings for p in m["pages"])
    size_kb = OUT_GZ.stat().st_size / 1024
    print(
        f"\n[✓] Teljes OCR kész ({time.time() - t0:.1f}s)! "
        f"{len(all_meetings)} ülés, {total_pages} oldal, {total_chars:,} karakter -> "
        f"{OUT_GZ} ({size_kb:.1f} KB)"
    )


if __name__ == "__main__":
    main()
