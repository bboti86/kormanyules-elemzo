#!/usr/bin/env python3
"""
Második kiadású, nagy felbontású (185–200 DPI) magyar OCR pipeline (v2) a 2010–2012. évi
126 kormányülési összefoglalóhoz (1 041 érdemi oldal: 126 címlap + 915 tartalmi oldal).

Fontos alapelv:
  NEM írja felül az eredeti (98 DPI-s) 'data/kormanyulesek_2010_2012_full_ocr.json.gz'
  állományt, hanem különálló párhuzamos kiadásként menti az eredményt:
    -> data/kormanyulesek_2010_2012_hires_ocr_v2.json.gz

Főbb technikai újítások a v1 (98 DPI) pipeline-hoz képest:
  1. Közel négyszeres képfelbontás (185 DPI a szövegoldalakon, 200 DPI a címlapokon).
  2. Enyhe Gauss-simítás (r=1.0) a kontrasztnyújtás ([26..126] -> [0..255]) előtt, amely
     felolvasztja az átlós 'NEM NYILVÁNOS' pecsét raszterpontjait és a ceruzás irattári
     számokat, miközben élesen megtartja a magyar hosszú ékezeteket (ő, ű, í, é, á).
  3. Megszakítás után folytatható (checkpointolt) 2-magos párhuzamos feldolgozás.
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
from PIL import Image, ImageFilter

REPO_DIR = Path(__file__).resolve().parent.parent
PDF_DIR = REPO_DIR / "letoltott_pdfek"
V1_OCR_GZ = REPO_DIR / "data" / "kormanyulesek_2010_2012_full_ocr.json.gz"
COVER_HIRES_JSON = REPO_DIR / "data" / "cover_hires_ocr.json"
OUT_V2_GZ = REPO_DIR / "data" / "kormanyulesek_2010_2012_hires_ocr_v2.json.gz"
CHECKPOINT_DIR = Path(
    os.environ.get(
        "HIRES_OCR_V2_CHECKPOINT_DIR",
        str(REPO_DIR / ".ocr_checkpoints_v2"),
    )
)

BODY_DPI = 185


def preprocess_hires_body_page(px: pymupdf.Pixmap) -> np.ndarray | None:
    raw_arr = np.frombuffer(px.samples, dtype=np.uint8).reshape(px.height, px.width)
    if (raw_arr < 200).mean() < 0.003:
        return None

    # A r=1.0 Gauss-szűrő összeolvasztja a 'NEM NYILVÁNOS' bélyegző 1px-es raszterpontjait
    im_blur = Image.frombytes("L", (px.width, px.height), px.samples).filter(
        ImageFilter.GaussianBlur(radius=1.0)
    )
    stretched = np.clip(
        (np.asarray(im_blur, dtype=np.float32) - 26.0) * (255.0 / (126.0 - 26.0)),
        0.0,
        255.0,
    ).astype(np.uint8)

    w = stretched.shape[1]
    cropped = stretched[:, int(w * 0.04) : int(w * 0.96)]

    has_ink = (cropped < 175).sum(axis=1) >= 4
    if not has_ink.any():
        return None
    idx = np.where(has_ink)[0]
    keep = np.zeros(len(cropped), dtype=bool)
    for delta in range(-7, 8):
        keep[np.clip(idx + delta, 0, len(cropped) - 1)] = True

    blocks: list[np.ndarray] = []
    in_run = False
    start = 0
    spacer = np.full((14, cropped.shape[1]), 255, dtype=np.uint8)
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


def process_slice_v2(task: tuple[str, str, list[dict], dict[str, str], str]) -> str:
    slice_id, pdf_path, slice_meetings, cover_map, ckpt_file = task
    ckpt = Path(ckpt_file)
    if ckpt.exists() and ckpt.stat().st_size > 80:
        return f"{slice_id} (cached)"

    t0 = time.time()
    doc = pymupdf.open(pdf_path)
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}

    out_meetings: list[dict] = []
    with tempfile.TemporaryDirectory(prefix=f"hires_v2_{slice_id}_") as tmp:
        img_paths: list[str] = []
        owners: list[tuple[int, int]] = []  # (local_m_idx, local_page_idx)

        for local_m_idx, m in enumerate(slice_meetings):
            global_idx = str(m["global_index"])
            m_copy = {
                "year": m["year"],
                "date_label": m["date_label"],
                "start_date": m["start_date"],
                "end_date": m["end_date"],
                "title": m["title"],
                "ocr_version": "v2_hires_185_200dpi",
                "pages": [],
            }
            for p_local_idx, p in enumerate(m["pages"]):
                pno_0 = int(p["pdf_page"]) - 1
                is_cov = bool(p.get("is_cover"))
                if is_cov and global_idx in cover_map and cover_map[global_idx].strip():
                    m_copy["pages"].append(
                        {
                            "pdf_page": int(p["pdf_page"]),
                            "is_cover": True,
                            "dpi": 200,
                            "text": cover_map[global_idx].strip(),
                        }
                    )
                else:
                    dpi_use = 200 if is_cov else BODY_DPI
                    px = doc[pno_0].get_pixmap(dpi=dpi_use, colorspace=pymupdf.csGRAY)
                    pre = preprocess_hires_body_page(px)
                    if pre is None:
                        m_copy["pages"].append(
                            {
                                "pdf_page": int(p["pdf_page"]),
                                "is_cover": is_cov,
                                "dpi": dpi_use,
                                "text": p.get("text", ""),
                            }
                        )
                        continue
                    pth = os.path.join(tmp, f"m{local_m_idx:02d}_p{p_local_idx:03d}.bmp")
                    Image.fromarray(pre).save(pth)
                    img_paths.append(pth)
                    m_copy["pages"].append(
                        {
                            "pdf_page": int(p["pdf_page"]),
                            "is_cover": is_cov,
                            "dpi": dpi_use,
                            "text": "",
                        }
                    )
                    owners.append((local_m_idx, len(m_copy["pages"]) - 1))
            out_meetings.append(m_copy)

        if img_paths:
            lst_path = os.path.join(tmp, "list.txt")
            Path(lst_path).write_text("\n".join(img_paths), encoding="utf-8")
            out_base = os.path.join(tmp, "out")
            subprocess.run(
                ["tesseract", lst_path, out_base, "-l", "hun", "--psm", "6"],
                capture_output=True,
                check=True,
                env=env,
            )
            raw_txt = Path(out_base + ".txt").read_text(encoding="utf-8", errors="replace")
            page_texts = raw_txt.split("\x0c")
            for (lm_i, lp_i), ptxt in zip(owners, page_texts):
                out_meetings[lm_i]["pages"][lp_i]["text"] = ptxt.strip()

    ckpt.parent.mkdir(parents=True, exist_ok=True)
    tmp_ckpt = ckpt.with_suffix(".json.part")
    tmp_ckpt.write_text(json.dumps(out_meetings, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_ckpt.replace(ckpt)
    dt = time.time() - t0
    return f"{slice_id}: {len(out_meetings)} ülés, {len(img_paths)} szövegoldal kész ({dt:.1f}s)"


def main() -> None:
    t0 = time.time()
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)

    with gzip.open(V1_OCR_GZ, "rt", encoding="utf-8") as f:
        v1_meetings = json.load(f)

    cover_map: dict[str, str] = {}
    if COVER_HIRES_JSON.exists():
        cover_map = json.loads(COVER_HIRES_JSON.read_text(encoding="utf-8"))

    by_year: dict[int, list[dict]] = {2010: [], 2011: [], 2012: []}
    for g_idx, m in enumerate(v1_meetings, start=1):
        m_tagged = dict(m)
        m_tagged["global_index"] = g_idx
        by_year[int(m["year"])].append(m_tagged)

    tasks: list[tuple[str, str, list[dict], dict[str, str], str]] = []
    slice_ckpts: list[Path] = []
    chunk_size = 3

    for yr in (2010, 2011, 2012):
        pdf_path = str(PDF_DIR / f"{yr}_osszes_kormanyules.pdf")
        ym = by_year[yr]
        for s_i in range(0, len(ym), chunk_size):
            sub = ym[s_i : s_i + chunk_size]
            sid = f"{yr}_{s_i:03d}"
            ckpt_p = CHECKPOINT_DIR / f"{sid}.json"
            slice_ckpts.append(ckpt_p)
            tasks.append((sid, pdf_path, sub, cover_map, str(ckpt_p)))

    print(
        f"[*] Nagy felbontású v2 OCR indítása ({len(tasks)} szelet, {BODY_DPI} DPI szövegoldalak + 200 DPI címlapok, 2 worker)...",
        flush=True,
    )
    done_cnt = 0
    with concurrent.futures.ProcessPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(process_slice_v2, t) for t in tasks]
        for fut in concurrent.futures.as_completed(futs):
            done_cnt += 1
            print(f"[{done_cnt}/{len(tasks)}] {fut.result()}", flush=True)

    merged: list[dict] = []
    for ckpt_p in slice_ckpts:
        merged.extend(json.loads(ckpt_p.read_text(encoding="utf-8")))

    OUT_V2_GZ.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUT_V2_GZ, "wt", encoding="utf-8", compresslevel=6) as gz:
        json.dump(merged, gz, ensure_ascii=False, indent=2)

    total_pages = sum(len(m["pages"]) for m in merged)
    total_chars = sum(len(p["text"]) for m in merged for p in m["pages"])
    dt = time.time() - t0
    print(
        f"[✓] KÉSZ! {len(merged)} ülés, {total_pages} oldal, {total_chars:,} karakter mentve ide: {OUT_V2_GZ} ({dt/60:.1f} perc)",
        flush=True,
    )


if __name__ == "__main__":
    main()
