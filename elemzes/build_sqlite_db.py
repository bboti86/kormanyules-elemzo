#!/usr/bin/env python3
"""
Felépíti a teljes szöveges keresőindexszel (SQLite FTS5) ellátott adatbázist
(data/kormanyulesek.sqlite) a teljes OCR korpuszból, a strukturált előterjesztésekből,
a jelenléti/helyettesítési adatokból, a nem-kormánytag résztvevőkből és a javadalmazási
bérköltség-számításokból. Közvetlenül kiszolgálja az MCP szervert is.
"""

from __future__ import annotations

import csv
import gzip
import json
import sqlite3
from pathlib import Path

from elemzes.extract_presenters import MEMBER_DEFS, extract_meeting_submissions

REPO_DIR = Path(__file__).resolve().parent.parent
ELEMZES_DIR = REPO_DIR / "elemzes"
DATA_DIR = REPO_DIR / "data"
FULL_OCR_GZ = DATA_DIR / "kormanyulesek_2010_2012_full_ocr.json.gz"
REMUNERATION_JSON = DATA_DIR / "orban_kormany_javadalmazas_2010_2026.json"
DB_PATH = DATA_DIR / "kormanyulesek.sqlite"


def load_csv_into_table(cur: sqlite3.Cursor, csv_path: Path, table_name: str) -> int:
    if not csv_path.exists():
        return 0
    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        rows = list(reader)
    if not cols:
        return 0
    col_defs = ", ".join(f'"{c}" TEXT' for c in cols)
    cur.execute(f'CREATE TABLE "{table_name}" ({col_defs})')
    placeholders = ", ".join("?" for _ in cols)
    cur.executemany(
        f'INSERT INTO "{table_name}" VALUES ({placeholders})',
        [[r[c] for c in cols] for r in rows],
    )
    return len(rows)


def main() -> None:
    with gzip.open(FULL_OCR_GZ, "rt", encoding="utf-8") as f:
        meetings = json.load(f)

    # Ülésenkénti időtartam és költség betöltése (ha már lefutott az extract_extremes_and_costs)
    cost_by_idx: dict[int, dict] = {}
    cost_csv = ELEMZES_DIR / "stat_4c_ules_koltseg.csv"
    if cost_csv.exists():
        with cost_csv.open("r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                cost_by_idx[int(r["meeting_index"])] = r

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
            topics_count INTEGER,
            submissions_count INTEGER NOT NULL,
            measured_duration INTEGER,
            duration_hours REAL,
            start_clock TEXT,
            end_clock TEXT,
            ministers_present INTEGER,
            ministers_absent INTEGER,
            all_employer_huf INTEGER,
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
        cover_txt = "\n".join(cover_pages)
        full_txt = "\n\n".join(p["text"] for p in m["pages"])

        subs = extract_meeting_submissions(m)
        total_subs += len(subs)
        ci = cost_by_idx.get(idx, {})

        cur.execute(
            """
            INSERT INTO meetings (
                id, year, date_label, start_date, end_date, title, page_count,
                topics_count, submissions_count, measured_duration, duration_hours,
                start_clock, end_clock, ministers_present, ministers_absent,
                all_employer_huf, cover_text, full_text
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                idx,
                m["year"],
                m["date_label"],
                m["start_date"],
                m["end_date"],
                m["title"],
                len(m["pages"]),
                int(ci["topics_count"]) if ci.get("topics_count") else len(subs),
                len(subs),
                1 if ci.get("measured_duration") == "True" else 0,
                float(ci["duration_hours"]) if ci.get("duration_hours") else None,
                ci.get("start_clock") or None,
                ci.get("end_clock") or None,
                int(ci["ministers_present"]) if ci.get("ministers_present") else None,
                int(ci["ministers_absent"]) if ci.get("ministers_absent") else None,
                int(ci["all_employer_huf"]) if ci.get("all_employer_huf") else None,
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

    # Analitikai CSV táblák betöltése az adatbázisba
    extra_tables = [
        ("stat_4a_miniszteri_jelenlet.csv", "minister_attendance"),
        ("stat_4a_helyettesitesek_matrix.csv", "substitution_pairs"),
        ("stat_4a_helyettesitesek_lista.csv", "substitution_events"),
        ("stat_4b_nem_kormanytagok.csv", "non_cabinet_participants"),
        ("stat_4c_ules_koltseg.csv", "meeting_costs"),
        ("stat_4c_eves_koltseg.csv", "yearly_costs"),
        ("stat_4d_visszatero_ugyek.csv", "recurring_issues"),
        ("stat_4d_tarca_eredmenyesseg.csv", "ministry_discipline"),
        ("stat_4d_het_napjai.csv", "weekday_distribution"),
        ("kormanytagok_osszesito.csv", "presenter_summary"),
        ("stat_2a_tarcak_aktivitas.csv", "ministry_activity"),
        ("stat_3a_kiemelt_ugyek.csv", "flagship_topics_timeline"),
        ("stat_5a_hataridok_kategoria.csv", "deadline_categories"),
        ("stat_5a_hataridok_felelos.csv", "deadline_by_ministry"),
        ("stat_5a_hataridok_egyedi_napok.csv", "deadline_dated_tasks"),
        ("stat_5b_jogszabaly_es_nyilvanossag.csv", "legal_instrument_tiers"),
        ("stat_5b_zart_hatarozatok_tarca.csv", "closed_decisions_by_ministry"),
        ("stat_5b_zart_hatarozatok_lista.csv", "closed_decisions_catalog"),
        ("stat_5c_napirend_elott_idovonal.csv", "preagenda_timeline"),
        ("stat_5c_napirend_elott_szereplok.csv", "preagenda_speakers_themes"),
        ("stat_5c_napirend_elott_esemenyek.csv", "preagenda_interventions"),
        ("stat_5d_penzosszegek_egyedi.csv", "budget_items_catalog"),
        ("stat_5d_penzosszegek_tarca.csv", "budget_by_ministry"),
        ("stat_5d_penzosszegek_szakterulet.csv", "budget_by_domain"),
        ("stat_7a_ki_kicsoda.csv", "who_is_who"),
        ("stat_7b_magyar_telepulesek.csv", "hungary_places"),
        ("stat_7b_megyek_osszesito.csv", "hungary_counties"),
        ("stat_7c_kulfoldi_orszagok.csv", "foreign_countries"),
    ]
    for fname, tname in extra_tables:
        load_csv_into_table(cur, ELEMZES_DIR / fname, tname)

    if REMUNERATION_JSON.exists():
        cur.execute("CREATE TABLE remuneration_reference (year INTEGER PRIMARY KEY, json_data TEXT)")
        rem = json.loads(REMUNERATION_JSON.read_text(encoding="utf-8"))
        for entry in rem.get("eves_bontas", []):
            cur.execute(
                "INSERT INTO remuneration_reference (year, json_data) VALUES (?, ?)",
                (entry["ev"], json.dumps(entry, ensure_ascii=False)),
            )

    conn.commit()
    conn.execute("VACUUM")
    conn.execute("PRAGMA journal_mode = DELETE")
    conn.close()

    size_mb = DB_PATH.stat().st_size / (1024 * 1024)
    print(f"[✓] Bővített SQLite + FTS5 adatbázis elkészült: {DB_PATH} ({size_mb:.2f} MB, {total_subs} előterjesztés)")


if __name__ == "__main__":
    main()
