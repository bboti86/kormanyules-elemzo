#!/usr/bin/env python3
"""
Központi konfiguráció a két párhuzamos OCR-kiadás ('v1' eredeti sima OCR vs. 'v2' nagy felbontású + AI-lektorált OCR)
nem-destruktív adat- és diagramgenerálásához.

Használat:
  - Alapértelmezett (v1): KORM_OCR_EDITION=v1  -> elemzes/, docs/assets/, docs/data/
  - AI-feljavított (v2):  KORM_OCR_EDITION=v2  -> elemzes/v2/, docs/assets_v2/, docs/data_v2/
"""

from __future__ import annotations

import os
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_DIR / "data"


def get_edition_paths() -> tuple[str, Path, Path, Path, Path, Path]:
    edition = os.environ.get("KORM_OCR_EDITION", "v1").strip().lower()
    if edition == "v2":
        return (
            "v2",
            DATA_DIR / "kormanyulesek_2010_2012_ai_javitott_v2.json.gz",
            REPO_DIR / "elemzes" / "v2",
            REPO_DIR / "docs" / "data_v2",
            REPO_DIR / "docs" / "assets_v2",
            DATA_DIR / "structured_meetings_2010_2012_v2.json",
        )
    return (
        "v1",
        DATA_DIR / "kormanyulesek_2010_2012_full_ocr.json.gz",
        REPO_DIR / "elemzes",
        REPO_DIR / "docs" / "data",
        REPO_DIR / "docs" / "assets",
        DATA_DIR / "structured_meetings_2010_2012.json",
    )
