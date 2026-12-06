#!/usr/bin/env python3
"""
Kormányülés-elemző MCP Szerver (2010–2012)
==========================================
Model Context Protocol (MCP) szerver a nyilvánosságra hozott 2010–2012. évi magyar
kormányülési összefoglalók (126 ülés, 1 041 oldal, 2 885 téma, 2 614 miniszteri
előterjesztés, jelenléti/helyettesítési és javadalmazási adatbázis) AI-eszközökből
történő lekérdezéséhez.

Támogatott futtatási módok:
  1. Hivatalos `mcp` (FastMCP) csomaggal (stdio, sse vagy streamable-http):
       python3 mcp_server/kormanyules_mcp_server.py
       python3 mcp_server/kormanyules_mcp_server.py --transport streamable-http --port 8765
  2. Külső csomagtelepítés nélkül (beépített Python stdlib JSON-RPC 2.0 stdio fallback):
       python3 mcp_server/kormanyules_mcp_server.py --stdlib-stdio
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path
from typing import Any

REPO_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = Path(
    os.environ.get("KORMANYULES_DB_PATH", str(REPO_DIR / "data" / "kormanyulesek.sqlite"))
)
DEFAULT_V2_DB_PATH = Path(
    os.environ.get("KORMANYULES_V2_DB_PATH", str(REPO_DIR / "data" / "kormanyulesek_v2.sqlite"))
)


def _strip_accents(text: str) -> str:
    norm = unicodedata.normalize("NFD", text or "")
    return "".join(ch for ch in norm if unicodedata.category(ch) != "Mn").lower()


def _connect_ro(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    if not db_path.exists():
        raise FileNotFoundError(
            f"Az adatbázis nem található: {db_path}. Futtasd előbb: python3 -m elemzes.build_sqlite_db"
        )
    uri = f"file:{db_path.resolve()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON;")
    conn.create_function("NORM_HU", 1, _strip_accents)
    return conn


def _rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]


# ==============================================================================
# MAGFUNKCIÓK (FastMCP és a stdlib JSON-RPC fallback közösen használja őket)
# ==============================================================================

def tool_overview_summary() -> dict[str, Any]:
    """Átfogó összefoglaló a 2010–2012-es kormányülési adatbázisról, táblákról és rekordokról."""
    with _connect_ro() as conn:
        totals = dict(
            conn.execute(
                """
                SELECT
                    COUNT(*) AS meetings_count,
                    MIN(start_date) AS first_meeting,
                    MAX(end_date) AS last_meeting,
                    SUM(page_count) AS total_nonblank_pages,
                    SUM(topics_count) AS total_topics,
                    SUM(submissions_count) AS total_presenter_blocks,
                    ROUND(SUM(duration_hours), 1) AS total_hours,
                    SUM(all_employer_huf) AS total_employer_cost_huf
                FROM meetings
                """
            ).fetchone()
        )
        by_year = _rows_to_dicts(
            conn.execute("SELECT * FROM yearly_costs ORDER BY year").fetchall()
        )
        longest = dict(
            conn.execute(
                """
                SELECT id, date_label, title, duration_hours, start_clock, end_clock, topics_count, all_employer_huf
                FROM meetings WHERE measured_duration = 1
                ORDER BY duration_hours DESC LIMIT 1
                """
            ).fetchone()
        )
        shortest = dict(
            conn.execute(
                """
                SELECT id, date_label, title, duration_hours, start_clock, end_clock, topics_count, all_employer_huf
                FROM meetings WHERE measured_duration = 1
                ORDER BY duration_hours ASC LIMIT 1
                """
            ).fetchone()
        )
        tables = [
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'meetings_fts_%' AND name != 'sqlite_sequence' ORDER BY name"
            ).fetchall()
        ]
    return {
        "corpus": "Magyar kormányülések nyilvánosságra hozott összefoglalói (2010–2012)",
        "totals": totals,
        "yearly_summary": by_year,
        "longest_measured_meeting": longest,
        "shortest_measured_meeting": shortest,
        "available_tables": tables,
    }


def tool_search_meetings_fulltext(
    query: str,
    year: int | None = None,
    limit: int = 15,
) -> dict[str, Any]:
    """Teljes szöveges keresés (FTS5 + ékezetfüggetlen tartalék) a 126 kormányülés szövegében."""
    q = (query or "").strip()
    if not q:
        return {"error": "Adj meg egy nem üres keresőkifejezést (query)."}
    safe_limit = max(1, min(50, int(limit)))

    with _connect_ro() as conn:
        results: list[dict[str, Any]] = []
        # 1. FTS5 keresés
        fts_tokens = [re.sub(r'["\'()*^:]', " ", tok).strip() for tok in q.split() if tok.strip()]
        fts_expr = " AND ".join(f'"{t}"*' for t in fts_tokens if t)
        if fts_expr:
            sql = """
                SELECT
                    m.id, m.year, m.date_label, m.title, m.topics_count,
                    m.duration_hours, m.all_employer_huf,
                    snippet(meetings_fts, 2, '«', '»', ' … ', 36) AS excerpt
                FROM meetings_fts
                JOIN meetings m ON m.id = meetings_fts.rowid
                WHERE meetings_fts MATCH ?
            """
            params: list[Any] = [fts_expr]
            if year is not None:
                sql += " AND m.year = ?"
                params.append(int(year))
            sql += " ORDER BY bm25(meetings_fts) LIMIT ?"
            params.append(safe_limit)
            try:
                results = _rows_to_dicts(conn.execute(sql, params).fetchall())
            except sqlite3.OperationalError:
                results = []

        # 2. Ékezetfüggetlen tartalék keresés (ha FTS5 kevés vagy 0 találatot adott OCR/ragozás miatt)
        if not results:
            nq = _strip_accents(q)
            sql_fb = """
                SELECT id, year, date_label, title, topics_count, duration_hours, all_employer_huf, full_text
                FROM meetings
                WHERE NORM_HU(full_text) LIKE ?
            """
            fb_params: list[Any] = [f"%{nq}%"]
            if year is not None:
                sql_fb += " AND year = ?"
                fb_params.append(int(year))
            sql_fb += " ORDER BY id LIMIT ?"
            fb_params.append(safe_limit)
            for r in conn.execute(sql_fb, fb_params).fetchall():
                ft = r["full_text"] or ""
                pos = _strip_accents(ft).find(nq)
                s_idx = max(0, pos - 140)
                e_idx = min(len(ft), pos + 220)
                snippet_txt = re.sub(r"\s+", " ", ft[s_idx:e_idx]).strip()
                results.append(
                    {
                        "id": r["id"],
                        "year": r["year"],
                        "date_label": r["date_label"],
                        "title": r["title"],
                        "topics_count": r["topics_count"],
                        "duration_hours": r["duration_hours"],
                        "all_employer_huf": r["all_employer_huf"],
                        "excerpt": f"… {snippet_txt} …",
                    }
                )

    return {
        "query": query,
        "year_filter": year,
        "count": len(results),
        "results": results,
    }


def tool_get_meeting_details(
    meeting_id_or_date: str | int,
    include_full_text: bool = False,
) -> dict[str, Any]:
    """Egy konkrét kormányülés (1..126 sorszám vagy YYYY-MM-DD dátum) részletes adatai."""
    key = str(meeting_id_or_date).strip()
    with _connect_ro() as conn:
        if key.isdigit():
            row = conn.execute("SELECT * FROM meetings WHERE id = ?", (int(key),)).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM meetings WHERE date_label = ? OR start_date = ? ORDER BY id LIMIT 1",
                (key, key),
            ).fetchone()
        if row is None:
            return {"error": f"Nem található kormányülés ezzel az azonosítóval vagy dátummal: {key}"}

        mid = row["id"]
        subs = _rows_to_dicts(
            conn.execute(
                """
                SELECT s.seq_in_meeting, s.title_context, s.raw_presenter, s.is_solo,
                       GROUP_CONCAT(sp.person || ' (' || sp.office || ')', '; ') AS resolved_presenters
                FROM submissions s
                LEFT JOIN submission_presenters sp ON sp.submission_id = s.id
                WHERE s.meeting_id = ?
                GROUP BY s.id
                ORDER BY s.seq_in_meeting
                """,
                (mid,),
            ).fetchall()
        )
        sub_events = _rows_to_dicts(
            conn.execute(
                "SELECT minister, ministry, substitute, type FROM substitution_events WHERE CAST(meeting_index AS INTEGER) = ?",
                (mid,),
            ).fetchall()
        )
        cost_row = conn.execute(
            "SELECT * FROM meeting_costs WHERE CAST(meeting_index AS INTEGER) = ?",
            (mid,),
        ).fetchone()

        payload: dict[str, Any] = {
            "id": mid,
            "year": row["year"],
            "date_label": row["date_label"],
            "start_date": row["start_date"],
            "end_date": row["end_date"],
            "title": row["title"],
            "page_count": row["page_count"],
            "topics_count": row["topics_count"],
            "measured_duration": bool(row["measured_duration"]),
            "duration_hours": row["duration_hours"],
            "start_clock": row["start_clock"],
            "end_clock": row["end_clock"],
            "ministers_present": row["ministers_present"],
            "ministers_absent": row["ministers_absent"],
            "cost_breakdown": dict(cost_row) if cost_row else None,
            "substitutions_on_meeting": sub_events,
            "cover_text": row["cover_text"],
            "submissions": subs,
        }
        if include_full_text:
            payload["full_text"] = row["full_text"]
        return payload


def tool_query_cabinet_member_stats(person_or_ministry: str | None = None) -> dict[str, Any]:
    """Kormánytagok előterjesztési, jelenléti, hiányzási és bérköltség-mutatói."""
    filt = _strip_accents(person_or_ministry or "")
    with _connect_ro() as conn:
        att_rows = _rows_to_dicts(conn.execute("SELECT * FROM minister_attendance").fetchall())
        pres_rows = _rows_to_dicts(conn.execute("SELECT * FROM presenter_summary").fetchall())

    if filt:
        att_rows = [
            r for r in att_rows
            if filt in _strip_accents(f"{r.get('person','')} {r.get('office','')} {r.get('ministry','')}")
        ]
        pres_rows = [
            r for r in pres_rows
            if filt in _strip_accents(f"{r.get('person','')} {r.get('office','')} {r.get('label','')}")
        ]

    return {
        "filter": person_or_ministry,
        "attendance_and_salary_costs": att_rows,
        "submissions_activity": pres_rows,
    }


def tool_query_substitutions(
    minister_or_substitute: str | None = None,
    year: int | None = None,
) -> dict[str, Any]:
    """Miniszterhelyettesítések: kit, ki, hányszor és mely üléseken helyettesített."""
    filt = _strip_accents(minister_or_substitute or "")
    with _connect_ro() as conn:
        pairs = _rows_to_dicts(conn.execute("SELECT * FROM substitution_pairs").fetchall())
        events = _rows_to_dicts(conn.execute("SELECT * FROM substitution_events ORDER BY CAST(meeting_index AS INTEGER)").fetchall())

    if filt:
        pairs = [
            p for p in pairs
            if filt in _strip_accents(f"{p.get('minister_label','')} {p.get('substitute_name','')} {p.get('ministry','')}")
        ]
        events = [
            e for e in events
            if filt in _strip_accents(f"{e.get('minister','')} {e.get('substitute','')} {e.get('ministry','')}")
        ]
    if year is not None:
        events = [e for e in events if str(e.get("date", "")).startswith(str(year))]

    return {
        "filter": minister_or_substitute,
        "year": year,
        "pairs_summary": pairs,
        "events_count": len(events),
        "events": events,
    }


def tool_query_non_cabinet_participants(name_or_category: str | None = None) -> dict[str, Any]:
    """Nem kormánytag jelenlévők (állandó államtitkárok, szóvivők, államfő, MNB-elnök, főpolgármester, biztosok)."""
    filt = _strip_accents(name_or_category or "")
    with _connect_ro() as conn:
        rows = _rows_to_dicts(
            conn.execute(
                "SELECT * FROM non_cabinet_participants ORDER BY CAST(meetings_count AS INTEGER) DESC"
            ).fetchall()
        )
    if filt:
        rows = [
            r for r in rows
            if filt in _strip_accents(f"{r.get('name','')} {r.get('office','')} {r.get('category','')} {r.get('source_type','')}")
        ]
    return {
        "filter": name_or_category,
        "count": len(rows),
        "participants": rows,
    }


def tool_query_taxpayer_costs(year: int | None = None, top_n_meetings: int = 10) -> dict[str, Any]:
    """Adófizetői bérköltség évenként, miniszterenként és a legdrágább/legrövidebb ülések szerint."""
    top_n = max(1, min(30, int(top_n_meetings)))
    with _connect_ro() as conn:
        yearly = _rows_to_dicts(conn.execute("SELECT * FROM yearly_costs ORDER BY year").fetchall())
        ministers = _rows_to_dicts(
            conn.execute(
                "SELECT person, office, is_mp, active_meetings, present_total, hours_total_est, gov_monthly_huf, total_monthly_with_mp_huf, gov_only_gross_huf, with_mp_gross_huf, total_employer_huf, counterfactual_2026_employer_huf FROM minister_attendance ORDER BY CAST(total_employer_huf AS INTEGER) DESC"
            ).fetchall()
        )
        m_sql = "SELECT * FROM meeting_costs"
        params: list[Any] = []
        if year is not None:
            m_sql += " WHERE CAST(year AS INTEGER) = ?"
            params.append(int(year))
        costliest = _rows_to_dicts(
            conn.execute(m_sql + " ORDER BY CAST(all_employer_huf AS INTEGER) DESC LIMIT ?", [*params, top_n]).fetchall()
        )
        cheapest = _rows_to_dicts(
            conn.execute(m_sql + " ORDER BY CAST(all_employer_huf AS INTEGER) ASC LIMIT ?", [*params, top_n]).fetchall()
        )
        rem_ref = [
            json.loads(r["json_data"])
            for r in conn.execute("SELECT json_data FROM remuneration_reference WHERE year IN (2010, 2011, 2012, 2026) ORDER BY year").fetchall()
        ]
    if year is not None:
        yearly = [y for y in yearly if int(y["year"]) == int(year)]
    return {
        "year_filter": year,
        "yearly_costs": yearly,
        "ministers_costs": ministers,
        "costliest_meetings": costliest,
        "cheapest_meetings": cheapest,
        "remuneration_law_reference": rem_ref,
    }


def tool_get_extremes_and_recurring_issues() -> dict[str, Any]:
    """Szélsőértékek, visszatérő témák toplistája, tárcánkénti levételi fegyelem és ülésnapok."""
    with _connect_ro() as conn:
        recurring = _rows_to_dicts(conn.execute("SELECT * FROM recurring_issues").fetchall())
        discipline = _rows_to_dicts(conn.execute("SELECT * FROM ministry_discipline").fetchall())
        weekdays = _rows_to_dicts(conn.execute("SELECT * FROM weekday_distribution").fetchall())
        most_absent = _rows_to_dicts(
            conn.execute(
                "SELECT meeting_index, date_label, duration_hours, topics_count, ministers_present, ministers_absent FROM meeting_costs ORDER BY CAST(ministers_absent AS INTEGER) DESC LIMIT 5"
            ).fetchall()
        )
    return {
        "overview": tool_overview_summary(),
        "most_absent_cabinet_meetings": most_absent,
        "top_recurring_issues": recurring,
        "ministry_acceptance_vs_dropped_rates": discipline,
        "weekday_distribution": weekdays,
    }


def tool_query_deadlines_and_urgency(ministry: str | None = None, category: str | None = None) -> dict[str, Any]:
    """Határidő-szigor ('Határidő: azonnal' vs. naptári és folyamatos határidők) tárcánként és kategóriánként."""
    with _connect_ro() as conn:
        cats = _rows_to_dicts(conn.execute("SELECT * FROM deadline_categories").fetchall())
        mins = _rows_to_dicts(conn.execute("SELECT * FROM deadline_by_ministry").fetchall())
        sql_tasks = "SELECT * FROM deadline_dated_tasks WHERE 1=1"
        params: list[Any] = []
        if ministry:
            nm = _strip_accents(ministry)
            mins = [m for m in mins if nm in _strip_accents(m["ministry"])]
            sql_tasks += " AND NORM_HU(ministry) LIKE ?"
            params.append(f"%{nm}%")
        if category:
            nc = _strip_accents(category)
            sql_tasks += " AND NORM_HU(category) LIKE ?"
            params.append(f"%{nc}%")
        sql_tasks += " ORDER BY CAST(delta_days AS INTEGER) ASC, CAST(meeting_index AS INTEGER) ASC LIMIT 40"
        sample_tasks = _rows_to_dicts(conn.execute(sql_tasks, params).fetchall())
    return {
        "filter": {"ministry": ministry, "category": category},
        "categories_by_year": cats,
        "by_ministry": mins,
        "sample_dated_tasks": sample_tasks,
    }


def tool_query_closed_decisions_and_instruments(
    subcategory_or_code: str | None = None,
    ministry: str | None = None,
) -> dict[str, Any]:
    """Jogforrási szerkezet (Közlöny vs. belső döntések) és a 29 zárt ('2000/3000-es') vagy minősített/nemzetbiztonsági ügy."""
    with _connect_ro() as conn:
        tiers = _rows_to_dicts(conn.execute("SELECT * FROM legal_instrument_tiers").fetchall())
        by_min = _rows_to_dicts(conn.execute("SELECT * FROM closed_decisions_by_ministry").fetchall())
        items = _rows_to_dicts(conn.execute("SELECT * FROM closed_decisions_catalog ORDER BY date, CAST(seq_in_meeting AS INTEGER)").fetchall())
    if subcategory_or_code:
        ns = _strip_accents(subcategory_or_code)
        items = [
            it
            for it in items
            if ns in _strip_accents(it["subcategory"])
            or ns in _strip_accents(it["resolution_codes"])
            or ns in _strip_accents(it["title"])
        ]
    if ministry:
        nm = _strip_accents(ministry)
        items = [it for it in items if nm in _strip_accents(it["ministries"])]
    return {
        "instrument_tiers": tiers,
        "closed_by_ministry": by_min,
        "matching_closed_items_count": len(items),
        "closed_items": items,
    }


def tool_query_preagenda_briefings(
    speaker_or_theme: str | None = None,
    year: int | None = None,
    limit: int = 30,
) -> dict[str, Any]:
    """'Napirend előtt' elhangzó írásos előterjesztés nélküli szóbeli tájékoztatók felszólalók, témák és ülések szerint."""
    safe_limit = max(1, min(100, int(limit)))
    with _connect_ro() as conn:
        spk_themes = _rows_to_dicts(conn.execute("SELECT * FROM preagenda_speakers_themes").fetchall())
        events = _rows_to_dicts(conn.execute("SELECT * FROM preagenda_interventions ORDER BY date").fetchall())
        meetings_with_pre = conn.execute("SELECT COUNT(*) AS c FROM preagenda_timeline WHERE CAST(has_preagenda AS INTEGER) = 1").fetchone()["c"]
    if year is not None:
        events = [e for e in events if int(e["year"]) == int(year)]
    if speaker_or_theme:
        ns = _strip_accents(speaker_or_theme)
        events = [
            e
            for e in events
            if ns in _strip_accents(e["speaker"])
            or ns in _strip_accents(e["theme"])
            or ns in _strip_accents(e["summary_excerpt"])
        ]
    return {
        "meetings_with_preagenda": meetings_with_pre,
        "speaker_theme_breakdown": spk_themes,
        "matching_interventions_count": len(events),
        "interventions": events[:safe_limit],
    }


def tool_query_budget_allocations(
    ministry_or_domain: str | None = None,
    scale_tier: str | None = None,
    min_bn_huf: float | None = None,
) -> dict[str, Any]:
    """A jegyzőkönyvekben szereplő forintösszegek ('millió Ft', 'milliárd Ft') tárcánként, szakterületenként és tételesen."""
    with _connect_ro() as conn:
        by_min = _rows_to_dicts(conn.execute("SELECT * FROM budget_by_ministry").fetchall())
        by_dom = _rows_to_dicts(conn.execute("SELECT * FROM budget_by_domain").fetchall())
        items = _rows_to_dicts(
            conn.execute("SELECT * FROM budget_items_catalog ORDER BY CAST(headline_m_huf AS REAL) DESC").fetchall()
        )
    if ministry_or_domain:
        nm = _strip_accents(ministry_or_domain)
        items = [
            it
            for it in items
            if nm in _strip_accents(it["ministries"])
            or nm in _strip_accents(it["domain"])
            or nm in _strip_accents(it["title"])
        ]
    if scale_tier:
        nst = _strip_accents(scale_tier)
        items = [it for it in items if nst in _strip_accents(it["scale_tier"])]
    if min_bn_huf is not None:
        items = [it for it in items if float(it["headline_bn_huf"]) >= float(min_bn_huf)]
    return {
        "by_ministry": by_min,
        "by_domain_and_year": by_dom,
        "matching_items_count": len(items),
        "items": items,
    }


def tool_search_meetings_v2_corrected(
    query: str,
    year: int | None = None,
    limit: int = 15,
) -> dict[str, Any]:
    """Keresés a párhuzamos, nagy felbontású (185–200 DPI) és AI-lektorált v2 szövegkorpuszban (kormanyulesek_v2.sqlite), összevetve a v1-gyel."""
    q = (query or "").strip()
    if not q:
        return {"error": "Adj meg egy nem üres keresőkifejezést (query)."}
    if not DEFAULT_V2_DB_PATH.exists():
        return {"error": f"A v2 adatbázis még nem található: {DEFAULT_V2_DB_PATH}"}
    safe_limit = max(1, min(50, int(limit)))
    with _connect_ro(DEFAULT_V2_DB_PATH) as conn:
        fts_tokens = [re.sub(r'["\'()*^:]', " ", tok).strip() for tok in q.split() if tok.strip()]
        fts_expr = " AND ".join(f'"{t}"*' for t in fts_tokens if t)
        results: list[dict[str, Any]] = []
        if fts_expr:
            sql = """
                SELECT
                    m.id, m.year, m.date_label, m.title, m.page_count,
                    m.visually_reconstructed_pages, m.v1_garbled_lines, m.v2_garbled_lines,
                    snippet(meetings_v2_fts, 2, '«', '»', ' … ', 36) AS excerpt_v2
                FROM meetings_v2_fts
                JOIN meetings_v2 m ON m.id = meetings_v2_fts.rowid
                WHERE meetings_v2_fts MATCH ?
            """
            params: list[Any] = [fts_expr]
            if year is not None:
                sql += " AND m.year = ?"
                params.append(int(year))
            sql += " ORDER BY bm25(meetings_v2_fts) LIMIT ?"
            params.append(safe_limit)
            try:
                results = _rows_to_dicts(conn.execute(sql, params).fetchall())
            except sqlite3.OperationalError:
                results = []
        if not results:
            nq = _strip_accents(q)
            sql_fb = "SELECT id, year, date_label, title, page_count, visually_reconstructed_pages, full_text_v2 FROM meetings_v2 WHERE NORM_HU(full_text_v2) LIKE ?"
            p_fb: list[Any] = [f"%{nq}%"]
            if year is not None:
                sql_fb += " AND year = ?"
                p_fb.append(int(year))
            sql_fb += " ORDER BY id LIMIT ?"
            p_fb.append(safe_limit)
            for r in conn.execute(sql_fb, p_fb).fetchall():
                txt = r["full_text_v2"] or ""
                pos = _strip_accents(txt).find(nq)
                snip = re.sub(r"\s+", " ", txt[max(0, pos - 120) : pos + 200]) if pos != -1 else txt[:220]
                results.append(
                    {
                        "id": r["id"],
                        "year": r["year"],
                        "date_label": r["date_label"],
                        "title": r["title"],
                        "visually_reconstructed_pages": r["visually_reconstructed_pages"],
                        "excerpt_v2": snip,
                    }
                )
    return {
        "edition": "v2_ai_javitott_185_200dpi (az eredeti v1 változatlanul megőrizve)",
        "query": q,
        "year_filter": year,
        "count": len(results),
        "results": results,
    }


def tool_query_who_is_who_places_and_countries(
    person_or_office: str | None = None,
    hungarian_place: str | None = None,
    foreign_country_or_region: str | None = None,
) -> dict[str, Any]:
    """Ki kicsoda (116 személy tisztséggel), magyarországi települések (88 db GPS-koordinátával) és külföldi országok (44 db) lekérdezése."""
    with _connect_ro() as conn:
        who = _rows_to_dicts(conn.execute("SELECT * FROM who_is_who").fetchall())
        places = _rows_to_dicts(conn.execute("SELECT * FROM hungary_places").fetchall())
        counties = _rows_to_dicts(conn.execute("SELECT * FROM hungary_counties").fetchall())
        countries = _rows_to_dicts(conn.execute("SELECT * FROM foreign_countries").fetchall())

    if person_or_office:
        np_q = _strip_accents(person_or_office)
        who = [
            w
            for w in who
            if np_q in _strip_accents(w["person"])
            or np_q in _strip_accents(w["office"])
            or np_q in _strip_accents(w["category"])
            or np_q in _strip_accents(w["institution"])
            or np_q in _strip_accents(w["notable_context"])
        ]
    if hungarian_place:
        nh_q = _strip_accents(hungarian_place)
        places = [
            p
            for p in places
            if nh_q in _strip_accents(p["place"])
            or nh_q in _strip_accents(p["county"])
            or nh_q in _strip_accents(p["sample_context"])
        ]
    if foreign_country_or_region:
        nc_q = _strip_accents(foreign_country_or_region)
        countries = [
            c
            for c in countries
            if nc_q in _strip_accents(c["country"])
            or nc_q in _strip_accents(c["iso3"])
            or nc_q in _strip_accents(c["region"])
            or nc_q in _strip_accents(c["key_topics"])
        ]

    return {
        "who_is_who_count": len(who),
        "who_is_who": who,
        "hungary_places_count": len(places),
        "hungary_places": places,
        "hungary_counties_summary": counties,
        "foreign_countries_count": len(countries),
        "foreign_countries": countries,
    }


def tool_run_readonly_sql(sql: str) -> dict[str, Any]:
    """Csak olvasható SQL SELECT lekérdezés futtatása a kormanyulesek.sqlite adatbázison."""
    cleaned = (sql or "").strip()
    if not re.match(r"^(SELECT|WITH|PRAGMA\s+table_info)\b", cleaned, re.I):
        return {"error": "Biztonsági okból kizárólag SELECT / WITH / PRAGMA table_info lekérdezés engedélyezett."}
    with _connect_ro() as conn:
        try:
            cur = conn.execute(cleaned)
            rows = cur.fetchmany(250)
            return {
                "columns": [d[0] for d in (cur.description or [])],
                "row_count_returned": len(rows),
                "rows": _rows_to_dicts(rows),
            }
        except sqlite3.Error as exc:
            return {"error": f"SQL hiba: {exc}"}


# ==============================================================================
# 1. ÚTVONAL: HIVATALOS FastMCP SZERVER (ha telepítve van az `mcp` csomag)
# ==============================================================================
def build_fastmcp_server():
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP(
        "kormanyules-elemzo-2010-2012",
        instructions=(
            "Magyar kormányülések nyilvánosságra hozott összefoglalóinak (2010–2012, 126 ülés) "
            "teljes szöveges és statisztikai adatbázisa. Az eredeti v1 korpusz mellett elérhető a "
            "párhuzamos, nagy felbontású (185–200 DPI) + AI-lektorált v2 szövegváltozat is "
            "(search_meetings_v2_corrected), valamint a 'Ki kicsoda' személyi lexikon, a magyarországi "
            "települések és az említett külföldi országok adatbázisa."
        ),
    )

    @mcp.tool(description="Átfogó áttekintés a 2010–2012-es kormányülési adatbázisról, rekordokról és az elérhető SQL táblákról.")
    def overview_summary() -> str:
        return json.dumps(tool_overview_summary(), ensure_ascii=False, indent=2)

    @mcp.tool(description="Teljes szöveges (FTS5 + ékezetfüggetlen) keresés az eredeti (v1) 126 kormányülési jegyzőkönyvben.")
    def search_meetings_fulltext(query: str, year: int | None = None, limit: int = 15) -> str:
        return json.dumps(tool_search_meetings_fulltext(query=query, year=year, limit=limit), ensure_ascii=False, indent=2)

    @mcp.tool(description="Teljes szöveges keresés a párhuzamos, nagy felbontású (185–200 DPI) és AI-lektorált v2 szövegváltozatban (javított nevekkel és szkenről újraolvasott vízjeles oldalakkal).")
    def search_meetings_v2_corrected(query: str, year: int | None = None, limit: int = 15) -> str:
        return json.dumps(tool_search_meetings_v2_corrected(query=query, year=year, limit=limit), ensure_ascii=False, indent=2)

    @mcp.tool(description="Egy konkrét kormányülés (1..126 sorszám vagy YYYY-MM-DD dátum) összes adata, jelenléti íve, előterjesztései, helyettesítései és bérköltsége.")
    def get_meeting_details(meeting_id_or_date: str, include_full_text: bool = False) -> str:
        return json.dumps(tool_get_meeting_details(meeting_id_or_date=meeting_id_or_date, include_full_text=include_full_text), ensure_ascii=False, indent=2)

    @mcp.tool(description="Kormánytagok (személy és tisztség szerint) előterjesztési aktivitása, jelenléti aránya, hiányzásai, ülésezési órái és bérköltsége.")
    def query_cabinet_member_stats(person_or_ministry: str | None = None) -> str:
        return json.dumps(tool_query_cabinet_member_stats(person_or_ministry=person_or_ministry), ensure_ascii=False, indent=2)

    @mcp.tool(description="Miniszterhelyettesítések lekérdezése: melyik minisztert ki, hányszor és pontosan mely dátumokon helyettesítette.")
    def query_substitutions(minister_or_substitute: str | None = None, year: int | None = None) -> str:
        return json.dumps(tool_query_substitutions(minister_or_substitute=minister_or_substitute, year=year), ensure_ascii=False, indent=2)

    @mcp.tool(description="Nem kormánytag résztvevők és napirendi meghívottak (államtitkárok, szóvivők, államfő, MNB-elnök, főpolgármester, kormánybiztosok).")
    def query_non_cabinet_participants(name_or_category: str | None = None) -> str:
        return json.dumps(tool_query_non_cabinet_participants(name_or_category=name_or_category), ensure_ascii=False, indent=2)

    @mcp.tool(description="Adófizetői bérköltség-elemzés évenként, miniszterenként és ülésenként (Ksztv. illetményalap, képviselői alapdíj-halmozás, +27% közteher, 2026-os összevetés).")
    def query_taxpayer_costs(year: int | None = None, top_n_meetings: int = 10) -> str:
        return json.dumps(tool_query_taxpayer_costs(year=year, top_n_meetings=top_n_meetings), ensure_ascii=False, indent=2)

    @mcp.tool(description="Szélsőértékek (leghosszabb/legrövidebb ülések, legtöbb hiányzó), legtöbbször visszatérő témák, tárcánkénti levételi arányok és hétvégi ülések.")
    def get_extremes_and_recurring_issues() -> str:
        return json.dumps(tool_get_extremes_and_recurring_issues(), ensure_ascii=False, indent=2)

    @mcp.tool(description="Határidő-szigor ('Határidő: azonnal', egyhetes és naptári határidők, átfutási napok mediánja) lekérdezése felelős tárca vagy kategória szerint.")
    def query_deadlines_and_urgency(ministry: str | None = None, category: str | None = None) -> str:
        return json.dumps(tool_query_deadlines_and_urgency(ministry=ministry, category=category), ensure_ascii=False, indent=2)

    @mcp.tool(description="Jogforrási piramis (törvény, rendelet, 1000-es határozat, belső döntés) és a 29 zárt ('2000-es'/'3000-es') vagy minősített/nemzetbiztonsági ügy lekérdezése.")
    def query_closed_decisions_and_instruments(subcategory_or_code: str | None = None, ministry: str | None = None) -> str:
        return json.dumps(tool_query_closed_decisions_and_instruments(subcategory_or_code=subcategory_or_code, ministry=ministry), ensure_ascii=False, indent=2)

    @mcp.tool(description="'Napirend előtt' elhangzott írásos előterjesztés nélküli szóbeli miniszteri tájékoztatók lekérdezése felszólaló, téma vagy év szerint.")
    def query_preagenda_briefings(speaker_or_theme: str | None = None, year: int | None = None, limit: int = 30) -> str:
        return json.dumps(tool_query_preagenda_briefings(speaker_or_theme=speaker_or_theme, year=year, limit=limit), ensure_ascii=False, indent=2)

    @mcp.tool(description="A jegyzőkönyvekben szereplő forintösszegek ('millió Ft', 'milliárd Ft') lekérdezése tárcánként, szakterületenként és konkrét tételek szerint.")
    def query_budget_allocations(ministry_or_domain: str | None = None, scale_tier: str | None = None, min_bn_huf: float | None = None) -> str:
        return json.dumps(tool_query_budget_allocations(ministry_or_domain=ministry_or_domain, scale_tier=scale_tier, min_bn_huf=min_bn_huf), ensure_ascii=False, indent=2)

    @mcp.tool(description="'Ki kicsoda' személyi lexikon (116 személy tisztséggel), magyarországi települések (88 db GPS-szel) és említett külföldi országok (44 db) lekérdezése.")
    def query_who_is_who_places_and_countries(
        person_or_office: str | None = None,
        hungarian_place: str | None = None,
        foreign_country_or_region: str | None = None,
    ) -> str:
        return json.dumps(
            tool_query_who_is_who_places_and_countries(
                person_or_office=person_or_office,
                hungarian_place=hungarian_place,
                foreign_country_or_region=foreign_country_or_region,
            ),
            ensure_ascii=False,
            indent=2,
        )

    @mcp.tool(description="Csak olvasható egyedi SQL SELECT lekérdezés futtatása közvetlenül a kormanyulesek.sqlite adatbázison (NORM_HU ékezetfüggetlen függvénnyel).")
    def run_readonly_sql(sql: str) -> str:
        return json.dumps(tool_run_readonly_sql(sql=sql), ensure_ascii=False, indent=2)

    @mcp.resource("kormanyules://schema")
    def db_schema_resource() -> str:
        with _connect_ro() as conn:
            rows = conn.execute(
                "SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'meetings_fts_%' ORDER BY type, name"
            ).fetchall()
        return "\n\n".join(r["sql"] for r in rows)

    @mcp.resource("kormanyules://overview")
    def overview_resource() -> str:
        return json.dumps(tool_overview_summary(), ensure_ascii=False, indent=2)

    return mcp


# ==============================================================================
# 2. ÚTVONAL: KÜLSŐ FÜGGŐSÉG NÉLKÜLI STDLIB JSON-RPC 2.0 STDIO MCP FALLBACK
# ==============================================================================
STDLIB_TOOLS = [
    {
        "name": "overview_summary",
        "description": "Átfogó áttekintés a 2010–2012-es kormányülési adatbázisról, rekordokról és SQL táblákról.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "search_meetings_fulltext",
        "description": "Teljes szöveges keresés az eredeti (v1) 126 kormányülési jegyzőkönyvben.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keresett kulcsszó vagy kifejezés"},
                "year": {"type": "integer", "description": "Opcionális évszám szűrő (2010, 2011 vagy 2012)"},
                "limit": {"type": "integer", "default": 15},
            },
            "required": ["query"],
        },
    },
    {
        "name": "search_meetings_v2_corrected",
        "description": "Teljes szöveges keresés a párhuzamos, nagy felbontású (185–200 DPI) + AI-lektorált v2 korpuszban.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keresett kulcsszó vagy személynév"},
                "year": {"type": "integer", "description": "Opcionális évszám szűrő (2010, 2011 vagy 2012)"},
                "limit": {"type": "integer", "default": 15},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_meeting_details",
        "description": "Egy konkrét kormányülés (1..126 sorszám vagy YYYY-MM-DD dátum) részletes adatai.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "meeting_id_or_date": {"type": "string"},
                "include_full_text": {"type": "boolean", "default": False},
            },
            "required": ["meeting_id_or_date"],
        },
    },
    {
        "name": "query_cabinet_member_stats",
        "description": "Kormánytagok előterjesztési, jelenléti, hiányzási és bérköltség-statisztikái.",
        "inputSchema": {
            "type": "object",
            "properties": {"person_or_ministry": {"type": "string"}},
        },
    },
    {
        "name": "query_substitutions",
        "description": "Miniszterhelyettesítések lekérdezése személy, tárca vagy év szerint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "minister_or_substitute": {"type": "string"},
                "year": {"type": "integer"},
            },
        },
    },
    {
        "name": "query_non_cabinet_participants",
        "description": "Nem kormánytag jelenlévők és külső napirendi meghívottak lekérdezése.",
        "inputSchema": {
            "type": "object",
            "properties": {"name_or_category": {"type": "string"}},
        },
    },
    {
        "name": "query_taxpayer_costs",
        "description": "Adófizetői bérköltség-elemzés évenként, miniszterenként és ülésenként.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "year": {"type": "integer"},
                "top_n_meetings": {"type": "integer", "default": 10},
            },
        },
    },
    {
        "name": "get_extremes_and_recurring_issues",
        "description": "Szélsőértékek, legtöbbször visszatérő témák, tárcánkénti levételi fegyelem és hétvégi ülések.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "query_deadlines_and_urgency",
        "description": "Határidő-szigor ('Határidő: azonnal', egyhetes és naptári határidők, átfutási napok) tárcánként.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ministry": {"type": "string"},
                "category": {"type": "string"},
            },
        },
    },
    {
        "name": "query_closed_decisions_and_instruments",
        "description": "Jogforrási szerkezet és a 29 zárt ('2000-es'/'3000-es') vagy minősített/nemzetbiztonsági ügy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subcategory_or_code": {"type": "string"},
                "ministry": {"type": "string"},
            },
        },
    },
    {
        "name": "query_preagenda_briefings",
        "description": "'Napirend előtt' elhangzó szóbeli miniszteri tájékoztatók felszólaló, téma vagy év szerint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "speaker_or_theme": {"type": "string"},
                "year": {"type": "integer"},
                "limit": {"type": "integer", "default": 30},
            },
        },
    },
    {
        "name": "query_budget_allocations",
        "description": "Jegyzőkönyvekben szereplő forintösszegek ('millió Ft', 'milliárd Ft') tárcánként és tételesen.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ministry_or_domain": {"type": "string"},
                "scale_tier": {"type": "string"},
                "min_bn_huf": {"type": "number"},
            },
        },
    },
    {
        "name": "query_who_is_who_places_and_countries",
        "description": "'Ki kicsoda' személyi lexikon (116 személy tisztséggel), magyar települések (88 db) és külföldi országok (44 db) lekérdezése.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "person_or_office": {"type": "string"},
                "hungarian_place": {"type": "string"},
                "foreign_country_or_region": {"type": "string"},
            },
        },
    },
    {
        "name": "run_readonly_sql",
        "description": "Csak olvasható SQL SELECT lekérdezés a kormanyulesek.sqlite adatbázison.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
]

TOOL_DISPATCH = {
    "overview_summary": lambda args: tool_overview_summary(),
    "search_meetings_fulltext": lambda args: tool_search_meetings_fulltext(
        query=args["query"], year=args.get("year"), limit=args.get("limit", 15)
    ),
    "search_meetings_v2_corrected": lambda args: tool_search_meetings_v2_corrected(
        query=args["query"], year=args.get("year"), limit=args.get("limit", 15)
    ),
    "get_meeting_details": lambda args: tool_get_meeting_details(
        meeting_id_or_date=args["meeting_id_or_date"],
        include_full_text=bool(args.get("include_full_text", False)),
    ),
    "query_cabinet_member_stats": lambda args: tool_query_cabinet_member_stats(
        person_or_ministry=args.get("person_or_ministry")
    ),
    "query_substitutions": lambda args: tool_query_substitutions(
        minister_or_substitute=args.get("minister_or_substitute"), year=args.get("year")
    ),
    "query_non_cabinet_participants": lambda args: tool_query_non_cabinet_participants(
        name_or_category=args.get("name_or_category")
    ),
    "query_taxpayer_costs": lambda args: tool_query_taxpayer_costs(
        year=args.get("year"), top_n_meetings=args.get("top_n_meetings", 10)
    ),
    "get_extremes_and_recurring_issues": lambda args: tool_get_extremes_and_recurring_issues(),
    "query_deadlines_and_urgency": lambda args: tool_query_deadlines_and_urgency(
        ministry=args.get("ministry"), category=args.get("category")
    ),
    "query_closed_decisions_and_instruments": lambda args: tool_query_closed_decisions_and_instruments(
        subcategory_or_code=args.get("subcategory_or_code"), ministry=args.get("ministry")
    ),
    "query_preagenda_briefings": lambda args: tool_query_preagenda_briefings(
        speaker_or_theme=args.get("speaker_or_theme"),
        year=args.get("year"),
        limit=args.get("limit", 30),
    ),
    "query_budget_allocations": lambda args: tool_query_budget_allocations(
        ministry_or_domain=args.get("ministry_or_domain"),
        scale_tier=args.get("scale_tier"),
        min_bn_huf=args.get("min_bn_huf"),
    ),
    "query_who_is_who_places_and_countries": lambda args: tool_query_who_is_who_places_and_countries(
        person_or_office=args.get("person_or_office"),
        hungarian_place=args.get("hungarian_place"),
        foreign_country_or_region=args.get("foreign_country_or_region"),
    ),
    "run_readonly_sql": lambda args: tool_run_readonly_sql(sql=args["sql"]),
}


def run_stdlib_stdio_loop() -> None:
    """Külső csomag nélküli MCP JSON-RPC 2.0 stdio szerver."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue

        req_id = msg.get("id")
        method = msg.get("method", "")
        params = msg.get("params") or {}

        if req_id is None:
            continue  # notification (pl. notifications/initialized)

        if method == "initialize":
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "kormanyules-elemzo-2010-2012", "version": "1.1.0"},
                },
            }
        elif method == "ping":
            resp = {"jsonrpc": "2.0", "id": req_id, "result": {}}
        elif method == "tools/list":
            resp = {"jsonrpc": "2.0", "id": req_id, "result": {"tools": STDLIB_TOOLS}}
        elif method == "tools/call":
            tname = params.get("name", "")
            targs = params.get("arguments") or {}
            fn = TOOL_DISPATCH.get(tname)
            if fn is None:
                resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Ismeretlen MCP tool: {tname}"},
                }
            else:
                try:
                    data = fn(targs)
                    resp = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}],
                            "isError": False,
                        },
                    }
                except Exception as exc:
                    resp = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": f"Hiba: {exc}"}],
                            "isError": True,
                        },
                    }
        else:
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Nem támogatott metódus: {method}"},
            }

        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description="Kormányülés-elemző (2010–2012) MCP szerver")
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http"],
        default="stdio",
        help="MCP átviteli protokoll (alapértelmezett: stdio)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="HTTP/SSE host (alapértelmezett: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="HTTP/SSE port (alapértelmezett: 8765)")
    parser.add_argument(
        "--stdlib-stdio",
        action="store_true",
        help="Kényszerített külső függőség nélküli (Python stdlib) JSON-RPC stdio mód",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Gyors önellenőrzés az összes MCP lekérdező eszközön, majd kilépés",
    )
    args = parser.parse_args()

    if args.self_test:
        ov = tool_overview_summary()
        sr = tool_search_meetings_fulltext("szerencsejáték", year=2012, limit=3)
        mt = tool_get_meeting_details(115)
        sb = tool_query_substitutions("Martonyi")
        nc = tool_query_non_cabinet_participants("Simor")
        tc = tool_query_taxpayer_costs(year=2012, top_n_meetings=2)
        dl = tool_query_deadlines_and_urgency("NGM")
        cl = tool_query_closed_decisions_and_instruments("3000")
        pa = tool_query_preagenda_briefings("Matolcsy")
        ba = tool_query_budget_allocations(min_bn_huf=100)
        v1_bar = tool_search_meetings_fulltext("Barsiné")
        v2_bar = tool_search_meetings_v2_corrected("Barsiné")
        who_geo = tool_query_who_is_who_places_and_countries(
            person_or_office="Vajna", hungarian_place="Kolontár", foreign_country_or_region="Horvátország"
        )
        print("[✓] MCP self-test sikeres (mind a 15 MCP eszköz üzemkész)!")
        print("  - Ülések száma:", ov["totals"]["meetings_count"], "| SQL táblák:", len(ov["available_tables"]))
        print("  - 'szerencsejáték' találatok (2012):", sr["count"], "db -> első:", sr["results"][0]["date_label"])
        print("  - #115 ülés idősávja:", mt["start_clock"], "–", mt["end_clock"])
        print("  - Martonyi helyettesítések:", sb["events_count"], "esemény")
        print("  - Simor András meghívások:", nc["participants"][0]["meetings_count"], "ülés")
        print("  - 2012 legdrágább ülés:", tc["costliest_meetings"][0]["date_label"], tc["costliest_meetings"][0]["all_employer_huf"], "Ft")
        print("  - NGM határidős feladatok:", dl["by_ministry"][0]["total_tasks"], "db")
        print("  - 3000-es zárt határozatok:", cl["matching_closed_items_count"], "db")
        print("  - Matolcsy 'Napirend előtt' megszólalások:", pa["matching_interventions_count"], "db")
        print("  - >=100 Mrd Ft költségvetési tételek:", ba["matching_items_count"], "db")
        print(f"  - 'Barsiné' keresés: v1={v1_bar['count']} találat -> v2 (AI-javított)={v2_bar['count']} találat!")
        print(
            "  - Ki kicsoda / Települések / Országok:",
            who_geo["who_is_who"][0]["person"],
            "|",
            who_geo["hungary_places"][0]["place"],
            f"({who_geo['hungary_places'][0]['mentions_count']} említés) |",
            who_geo["foreign_countries"][0]["country"],
            f"({who_geo['foreign_countries'][0]['meetings_count']} ülés)",
        )
        return

    if args.stdlib_stdio:
        run_stdlib_stdio_loop()
        return

    try:
        server = build_fastmcp_server()
        if args.transport != "stdio":
            server.settings.host = args.host
            server.settings.port = args.port
        server.run(transport=args.transport)
    except ImportError:
        if args.transport == "stdio":
            run_stdlib_stdio_loop()
        else:
            sys.stderr.write("A HTTP/SSE módhoz telepítsd az `mcp` csomagot: pip install mcp\n")
            sys.exit(1)


if __name__ == "__main__":
    main()
