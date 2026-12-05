#!/usr/bin/env python3
"""
Felépíti a teljes szöveges keresőindexszel (SQLite FTS5) ellátott adatbázist
(data/kormanyulesek.sqlite) a teljes OCR korpuszból és a strukturált előterjesztésekből.
Ez az adatbázis közvetlenül kiszolgálja a későbbi elemzéseket és az MCP szervert is.
"""

from __future__ import annotations

import gzip
import json
import sqlite3
from pathlib import Path

from elemzes.extract_presenters import MEMBER_DEFS, extract_meeting_submissions

REPO_DIR = Path(__file__).resolve().parent.parent
FULL_OCR_GZ = REPO_DIR / "data" / "kormanyulesek_2010_2012_full_ocr.json.gz"
DB_PATH = REPO_DIR / "data" / "kormanyulesek.sqlite"


def main() -> None:
    with gzip.open(FULL_OCR_GZ, "rt", encoding="utf-8") as f:
        meetings = json.load(f)

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()

    cur.executescript(
        """
        PRAGMA journal_mode = WAL;
        CREATE TABLE meetings (
            id INTEGER PRIMARY KEY,
            year INTEGER NOT NULL,
            date_label TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            title TEXT NOT NULL,
            page_count INTEGER NOT NULL,
            submissions_count INTEGER NOT NULL,
            cover_text TEXT,
            full_text TEXT
        );

        CREATE TABLE submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            meeting_id INTEGER NOT NULL REFERENCES meetings(id),
            seq_in_meeting INTEGER NOT NULL,
            title_context TEXT,
            raw_presenter TEXT,
            is_solo INTEGER NOT NULL
        );

        CREATE TABLE submission_presenters (
            submission_id INTEGER NOT NULL REFERENCES submissions(id),
            member_key TEXT NOT NULL,
            person TEXT NOT NULL,
            office TEXT NOT NULL,
            is_solo INTEGER NOT NULL
        );

        CREATE VIRTUAL TABLE meetings_fts USING fts5(
            date_label,
            title,
            full_text,
            content='meetings',
            content_rowid='id'
        );
        """
    )

    total_subs = 0
    for idx, m in enumerate(meetings, start=1):
        cover_pages = [p["text"] for p in m["pages"] if p.get("is_cover")]
        body_pages = [p["text"] for p in m["pages"] if not p.get("is_cover")]
        cover_txt = "\n".join(cover_pages)
        full_txt = "\n\n".join(p["text"] for p in m["pages"])

        subs = extract_meeting_submissions(m)
        total_subs += len(subs)

        cur.execute(
            """
            INSERT INTO meetings (id, year, date_label, start_date, end_date, title, page_count, submissions_count, cover_text, full_text)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                idx,
                m["year"],
                m["date_label"],
                m["start_date"],
                m["end_date"],
                m["title"],
                len(m["pages"]),
                len(subs),
                cover_txt,
                full_txt,
            ),
        )
        cur.execute(
            "INSERT INTO meetings_fts(rowid, date_label, title, full_text) VALUES (?, ?, ?, ?)",
            (idx, m["date_label"], m["title"], full_txt),
        )

        for s_i, s in enumerate(subs, start=1):
            cur.execute(
                """
                INSERT INTO submissions (meeting_id, seq_in_meeting, title_context, raw_presenter, is_solo)
                VALUES (?, ?, ?, ?, ?)
                """,
                (idx, s_i, s["title_context"], s["raw_presenter"], 1 if s["is_solo"] else 0),
            )
            sub_id = cur.lastrowid
            for mk in s["members"]:
                mdef = MEMBER_DEFS[mk]
                cur.execute(
                    """
                    INSERT INTO submission_presenters (submission_id, member_key, person, office, is_solo)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (sub_id, mk, mdef["person"], mdef["office"], 1 if s["is_solo"] else 0),
                )

    conn.commit()
    conn.execute("VACUUM")
    conn.close()

    size_mb = DB_PATH.stat().st_size / (1024 * 1024)
    print(f"[✓] SQLite + FTS5 adatbázis elkészült: {DB_PATH} ({size_mb:.2f} MB, {total_subs} előterjesztés)")


if __name__ == "__main__":
    main()
