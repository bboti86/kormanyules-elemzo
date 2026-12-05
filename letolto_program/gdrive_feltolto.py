#!/usr/bin/env python3
"""
Feltölti a letöltött és dátum szerint rendszerezett kormányülési PDF-eket a Google Drive-ra.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_LOCAL_DIR = Path(__file__).resolve().parent / "letoltott_pdfek"
DEFAULT_ROOT_NAME = "Kormányülések összefoglalói"


def run_gdrive(args: list[str]) -> str:
    proc = subprocess.run(
        ["gdrive", *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def find_or_create_folder(name: str, parent_id: str | None = None) -> str:
    ls_cmd = ["readonly", "ls", "--json"]
    if parent_id:
        ls_cmd.insert(2, parent_id)
    out = run_gdrive(ls_cmd)
    items = json.loads(out) if out else []
    for item in items:
        if (
            item.get("name") == name
            and item.get("mimeType") == "application/vnd.google-apps.folder"
        ):
            return item["id"]

    mkdir_cmd = ["mutate", "mkdir", name]
    if parent_id:
        mkdir_cmd.extend(["--parent", parent_id])
    res = run_gdrive(mkdir_cmd)
    match = re.search(r"\(ID:\s*([^\)]+)\)", res)
    if not match:
        raise RuntimeError(f"Nem sikerült kinyerni a mappa ID-t: {res}")
    return match.group(1)


def list_existing_filenames(folder_id: str) -> set[str]:
    out = run_gdrive(["readonly", "ls", folder_id, "--json"])
    items = json.loads(out) if out else []
    return {item.get("name", "") for item in items}


def upload_one(file_path: Path, parent_id: str) -> tuple[Path, str]:
    res = run_gdrive(["mutate", "upload", str(file_path), "--parent", parent_id])
    return file_path, res


def main() -> int:
    parser = argparse.ArgumentParser(
        description="A letöltött kormányülési PDF-ek szinkronizálása Google Drive mappákba."
    )
    parser.add_argument(
        "--in-dir",
        type=Path,
        default=DEFAULT_LOCAL_DIR,
        help="A helyi PDF-eket tartalmazó mappa (alapértelmezett: ./letoltott_pdfek)",
    )
    parser.add_argument(
        "--root-folder-id",
        type=str,
        default=None,
        help="Meglévő Google Drive célmappa ID (ha nincs megadva, név alapján keresi/hozza létre)",
    )
    parser.add_argument(
        "--root-name",
        type=str,
        default=DEFAULT_ROOT_NAME,
        help=f"Főmappa neve Google Drive-on (alapértelmezett: '{DEFAULT_ROOT_NAME}')",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=6,
        help="Párhuzamos feltöltések száma (alapértelmezett: 6)",
    )
    args = parser.parse_args()

    if not args.in_dir.exists():
        print(f"Hiba: A helyi mappa nem létezik: {args.in_dir}", file=sys.stderr)
        return 1

    root_id = args.root_folder_id or find_or_create_folder(args.root_name)
    root_url = run_gdrive(["readonly", "url", root_id])
    print(f"[*] Google Drive főmappa: {root_url} (ID: {root_id})")

    tasks: list[tuple[Path, str]] = []
    year_dirs = sorted(p for p in args.in_dir.iterdir() if p.is_dir())

    for year_dir in year_dirs:
        folder_id = find_or_create_folder(year_dir.name, parent_id=root_id)
        existing = list_existing_filenames(folder_id)
        pdfs = sorted(year_dir.glob("*.pdf"))
        missing = [p for p in pdfs if p.name not in existing]
        print(
            f"[*] Év mappa '{year_dir.name}': {len(pdfs)} helyi PDF, "
            f"{len(pdfs) - len(missing)} már fent van, {len(missing)} feltöltendő."
        )
        for pdf in missing:
            tasks.append((pdf, folder_id))

    root_existing = list_existing_filenames(root_id)
    for merged_pdf in sorted(args.in_dir.glob("*_osszes_kormanyules.pdf")):
        if merged_pdf.name not in root_existing:
            tasks.append((merged_pdf, root_id))
    for catalog_name in ("jegyzek.csv", "manifest.json"):
        cat_path = args.in_dir / catalog_name
        if cat_path.exists() and catalog_name not in root_existing:
            tasks.append((cat_path, root_id))

    if not tasks:
        print("[✓] Minden fájl naprakész a Google Drive-on!")
        return 0

    print(f"\n[*] Összesen {len(tasks)} fájl feltöltése ({args.workers} szállal)...")
    done = 0
    errors = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        future_map = {pool.submit(upload_one, path, pid): path for path, pid in tasks}
        for fut in concurrent.futures.as_completed(future_map):
            src = future_map[fut]
            done += 1
            try:
                _, msg = fut.result()
                print(f"  [{done}/{len(tasks)}] OK: {src.parent.name}/{src.name} -> {msg}")
            except Exception as exc:
                errors += 1
                print(f"  [{done}/{len(tasks)}] HIBA: {src.name}: {exc}", file=sys.stderr)

    print(f"\n[✓] Feltöltés kész! Hibák száma: {errors}")
    print(f"    Google Drive link: {root_url}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
