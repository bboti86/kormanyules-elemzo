#!/usr/bin/env python3
"""
Feldolgozza a teljes szöveges OCR korpuszt, kinyeri minden kormányülés összes
előterjesztőjét ('Előterjesztő:' sorok), feloldja a pontos személy + tisztség
párosokat az adott ülés dátuma alapján, és szétválasztja:
  - az EGYÉNI előterjesztéseket (amikor egyetlen előterjesztő jegyzi a témát)
  - a KÖZÖS (társ-) előterjesztéseket (amikor több kormánytag közösen jegyzi)

Kimenetek:
  - elemzes/kormanytagok_ulesenkent.csv  (meeting × kormánytag mátrix R ggplot2-höz)
  - elemzes/kormanytagok_osszesito.csv   (kormánytagonkénti összesítés)
  - data/structured_meetings_2010_2012.json (strukturált ülés- és előterjesztés-adatok)
"""

from __future__ import annotations

import csv
import difflib
import gzip
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
FULL_OCR_GZ = REPO_DIR / "data" / "kormanyulesek_2010_2012_full_ocr.json.gz"
OUT_MATRIX_CSV = Path(__file__).resolve().parent / "kormanytagok_ulesenkent.csv"
OUT_SUMMARY_CSV = Path(__file__).resolve().parent / "kormanytagok_osszesito.csv"
OUT_STRUCTURED_JSON = REPO_DIR / "data" / "structured_meetings_2010_2012.json"


def strip_accents(s: str) -> str:
    norm = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in norm if not unicodedata.combining(ch)).lower()


# Kormánytagok + tisztségek definíciója hivatali időszakkal (tenure_start, tenure_end)
MEMBER_DEFS: dict[str, dict] = {
    "navracsics_kim": {
        "person": "Navracsics Tibor",
        "office": "közigazgatási és igazságügyi miniszter",
        "label": "Navracsics Tibor\n(közigazgatási és igazságügyi miniszter)",
        "short_label": "Navracsics Tibor – közigazgatási és igazságügyi min.",
        "tenure_start": "2010-05-29",
        "tenure_end": "2012-12-31",
    },
    "matolcsy_ngm": {
        "person": "Matolcsy György",
        "office": "nemzetgazdasági miniszter",
        "label": "Matolcsy György\n(nemzetgazdasági miniszter)",
        "short_label": "Matolcsy György – nemzetgazdasági miniszter",
        "tenure_start": "2010-05-29",
        "tenure_end": "2012-12-31",
    },
    "fellegi_nfm": {
        "person": "Fellegi Tamás",
        "office": "nemzeti fejlesztési miniszter",
        "label": "Fellegi Tamás\n(nemzeti fejlesztési miniszter)",
        "short_label": "Fellegi Tamás – nemzeti fejlesztési miniszter",
        "tenure_start": "2010-05-29",
        "tenure_end": "2011-12-14",
    },
    "nemethne_nfm": {
        "person": "Németh Lászlóné",
        "office": "nemzeti fejlesztési miniszter",
        "label": "Németh Lászlóné\n(nemzeti fejlesztési miniszter)",
        "short_label": "Németh Lászlóné – nemzeti fejlesztési miniszter",
        "tenure_start": "2011-12-15",
        "tenure_end": "2012-12-31",
    },
    "pinter_bm": {
        "person": "Pintér Sándor",
        "office": "belügyminiszter",
        "label": "Pintér Sándor\n(belügyminiszter)",
        "short_label": "Pintér Sándor – belügyminiszter",
        "tenure_start": "2010-05-29",
        "tenure_end": "2012-12-31",
    },
    "fazekas_vm": {
        "person": "Fazekas Sándor",
        "office": "vidékfejlesztési miniszter",
        "label": "Fazekas Sándor\n(vidékfejlesztési miniszter)",
        "short_label": "Fazekas Sándor – vidékfejlesztési miniszter",
        "tenure_start": "2010-05-29",
        "tenure_end": "2012-12-31",
    },
    "rethelyi_nefmi": {
        "person": "Réthelyi Miklós",
        "office": "nemzeti erőforrás miniszter",
        "label": "Réthelyi Miklós\n(nemzeti erőforrás miniszter)",
        "short_label": "Réthelyi Miklós – nemzeti erőforrás miniszter",
        "tenure_start": "2010-05-29",
        "tenure_end": "2012-05-13",
    },
    "balog_emmi": {
        "person": "Balog Zoltán",
        "office": "emberi erőforrások minisztere",
        "label": "Balog Zoltán\n(emberi erőforrások minisztere)",
        "short_label": "Balog Zoltán – emberi erőforrások minisztere",
        "tenure_start": "2012-05-14",
        "tenure_end": "2012-12-31",
    },
    "martonyi_kum": {
        "person": "Martonyi János",
        "office": "külügyminiszter",
        "label": "Martonyi János\n(külügyminiszter)",
        "short_label": "Martonyi János – külügyminiszter",
        "tenure_start": "2010-05-29",
        "tenure_end": "2012-12-31",
    },
    "hende_hm": {
        "person": "Hende Csaba",
        "office": "honvédelmi miniszter",
        "label": "Hende Csaba\n(honvédelmi miniszter)",
        "short_label": "Hende Csaba – honvédelmi miniszter",
        "tenure_start": "2010-05-29",
        "tenure_end": "2012-12-31",
    },
    "semjen_tnm": {
        "person": "Semjén Zsolt",
        "office": "miniszterelnök-helyettes, tárca nélküli miniszter",
        "label": "Semjén Zsolt\n(miniszterelnök-helyettes, tárca nélküli min.)",
        "short_label": "Semjén Zsolt – miniszterelnök-h., tárca nélküli min.",
        "tenure_start": "2010-05-29",
        "tenure_end": "2012-12-31",
    },
    "varga_me": {
        "person": "Varga Mihály",
        "office": "Miniszterelnökséget vezető államtitkár",
        "label": "Varga Mihály\n(Miniszterelnökséget vezető államtitkár)",
        "short_label": "Varga Mihály – Miniszterelnökséget vez. államtitkár",
        "tenure_start": "2010-05-29",
        "tenure_end": "2012-06-01",
    },
    "lazar_me": {
        "person": "Lázár János",
        "office": "Miniszterelnökséget vezető államtitkár",
        "label": "Lázár János\n(Miniszterelnökséget vezető államtitkár)",
        "short_label": "Lázár János – Miniszterelnökséget vez. államtitkár",
        "tenure_start": "2012-06-02",
        "tenure_end": "2012-12-31",
    },
    "varga_tnm": {
        "person": "Varga Mihály",
        "office": "tárca nélküli miniszter (pénzügyi szervezetek)",
        "label": "Varga Mihály\n(tárca nélküli miniszter)",
        "short_label": "Varga Mihály – tárca nélküli miniszter",
        "tenure_start": "2012-06-02",
        "tenure_end": "2012-12-31",
    },
    "fellegi_tnm": {
        "person": "Fellegi Tamás",
        "office": "tárca nélküli miniszter (pénzügyi szervezetek)",
        "label": "Fellegi Tamás\n(tárca nélküli miniszter)",
        "short_label": "Fellegi Tamás – tárca nélküli miniszter",
        "tenure_start": "2011-12-15",
        "tenure_end": "2012-06-01",
    },
    "orban_pm": {
        "person": "Orbán Viktor",
        "office": "miniszterelnök",
        "label": "Orbán Viktor\n(miniszterelnök)",
        "short_label": "Orbán Viktor – miniszterelnök",
        "tenure_start": "2010-05-29",
        "tenure_end": "2012-12-31",
    },
    "kormanybiztos_egyeb": {
        "person": "Kormánybiztosok / egyéb",
        "office": "kormánybiztos, miniszterelnöki biztos, egyéb",
        "label": "Kormánybiztosok és egyéb\nelőterjesztők",
        "short_label": "Kormánybiztosok / egyéb előterjesztők",
        "tenure_start": "2010-05-29",
        "tenure_end": "2012-12-31",
    },
}


CANONICAL_FUZZY_TARGETS: list[tuple[str, str]] = [
    ("kozigazgatasi es igazsagugyi miniszter", "ROLE_KIM"),
    ("nemzetgazdasagi miniszter", "ROLE_NGM"),
    ("nemzeti fejlesztesi miniszter", "ROLE_NFM"),
    ("videkfejlesztesi miniszter", "ROLE_VM"),
    ("belugyminiszter", "ROLE_BM"),
    ("kulugyminiszter", "ROLE_KUM"),
    ("honvedelmi miniszter", "ROLE_HM"),
    ("nemzeti eroforras miniszter", "ROLE_EROF"),
    ("emberi eroforrasok minisztere", "ROLE_EROF"),
    ("miniszterelnokseget vezeto allamtitkar", "ROLE_ME_AT"),
    ("tarca nelkuli miniszter", "ROLE_TNM"),
    ("miniszterelnok-helyettes", "ROLE_MEH"),
    ("miniszterelnok", "ROLE_PM"),
]


def classify_clause_to_role(clause_raw: str) -> list[str]:
    """Egy előterjesztői szövegrészletből kinyeri a kanonikus tisztség(ek)et OCR-tűrően."""
    c = strip_accents(clause_raw)
    c = re.sub(r"[^a-z0-9\s-]", " ", c)
    c = " ".join(c.split())
    if not c or len(c) < 4:
        return []

    roles: list[str] = []

    # 1. Explicit, egymástól jól elkülönülő szótövek ellenőrzése
    if re.search(r"kozig[a-z]*|igazs[a-z]*ugy|[ai]gazs[a-z]{2,}", c):
        roles.append("ROLE_KIM")
    if re.search(r"nemzetgazd|gazdasagi\s+m", c):
        roles.append("ROLE_NGM")
    if re.search(r"v[i1l]?d[e]?kf[e]?jl|foldmuvel", c):
        roles.append("ROLE_VM")
    # Nemzeti fejlesztési (ügyelve, hogy a vidékfejlesztési ne aktiválja)
    c_no_vm = re.sub(r"v[i1l]?d[e]?kfejlesztesi", "", c)
    if re.search(r"(nemz[a-z]*|n[a-z]{3,6}ti)\s+[ft][e]?jl|fejlesztesi\s+min", c_no_vm):
        roles.append("ROLE_NFM")
    if re.search(r"b[e]?l[u]?gym|belugy", c):
        roles.append("ROLE_BM")
    if re.search(r"k[u]?l[u]?gym|kulugy", c):
        roles.append("ROLE_KUM")
    if re.search(r"honv[e]?d", c):
        roles.append("ROLE_HM")
    if re.search(r"er[o]?forr|emberi\s+er", c):
        roles.append("ROLE_EROF")
    if re.search(r"miniszterelnokseget\s+vez|vezeto\s+allamtitk", c):
        roles.append("ROLE_ME_AT")
    if re.search(r"tarca\s+nelk", c):
        roles.append("ROLE_TNM")
    elif re.search(r"miniszterelnok\s*-\s*helyettes|miniszterelnok\s+helyettes", c) and "ROLE_KIM" not in roles:
        roles.append("ROLE_MEH")
    if re.search(r"\bminiszterelnok\b", c) and not re.search(
        r"miniszterelnok(seget|\s*-?\s*helyettes|i\s+biztos)", c
    ):
        roles.append("ROLE_PM")
    if re.search(r"kormanybiztos|miniszterelnoki\s+biztos|kehi|jegybank|mnb|allamtitkar", c) and "ROLE_ME_AT" not in roles:
        if not roles:
            roles.append("ROLE_OTHER")

    if roles:
        return roles

    # 2. Fuzzy SequenceMatcher tartalék erősen vízjelezett OCR-sorokra
    best_role = None
    best_score = 0.0
    for target_str, r_code in CANONICAL_FUZZY_TARGETS:
        sc = difflib.SequenceMatcher(None, c, target_str).ratio()
        if sc > best_score:
            best_score = sc
            best_role = r_code
    if best_role and best_score >= 0.58:
        return [best_role]

    if "miniszter" in c or "biztos" in c or "elnok" in c:
        return ["ROLE_OTHER"]
    return []


def map_role_to_member(role: str, start_date: str, context_text: str) -> str:
    ctx = strip_accents(context_text)
    if role == "ROLE_KIM":
        return "navracsics_kim"
    if role == "ROLE_NGM":
        return "matolcsy_ngm"
    if role == "ROLE_NFM":
        return "fellegi_nfm" if start_date <= "2011-12-14" else "nemethne_nfm"
    if role == "ROLE_VM":
        return "fazekas_vm"
    if role == "ROLE_BM":
        return "pinter_bm"
    if role == "ROLE_KUM":
        return "martonyi_kum"
    if role == "ROLE_HM":
        return "hende_hm"
    if role == "ROLE_EROF":
        return "rethelyi_nefmi" if start_date <= "2012-05-13" else "balog_emmi"
    if role == "ROLE_ME_AT":
        return "varga_me" if start_date <= "2012-06-01" else "lazar_me"
    if role in ("ROLE_TNM", "ROLE_MEH"):
        # Pénzügyi szervezetekkel (IMF/EU) kapcsolatos tárca nélküli miniszter 2011. dec. 15-től
        if start_date >= "2011-12-15" and re.search(
            r"nemzetkozi\s+penzugyi|valutaalap|\bimf\b|penzugyi\s+szervezet|eloitelet|hiteltargyal",
            ctx,
        ):
            return "fellegi_tnm" if start_date <= "2012-06-01" else "varga_tnm"
        return "semjen_tnm"
    if role == "ROLE_PM":
        return "orban_pm"
    return "kormanybiztos_egyeb"


ELOT_LINE_RE = re.compile(
    r"^\s*[EF]l[őöoŐÖO0óÓűú]?terjeszt[őöoŐÖO0óÓ](?!\s*[eé]s|\s*ek)\s*[:;.,-]?\s*(.*)$",
    re.IGNORECASE,
)

STOP_NEXT_LINE_RE = re.compile(
    r"^(A\s+Korm[áa]ny|Az\s+el[őöo]terjeszt|A\s+jelent[ée]s|A\s+minisztereln[öoő]k|"
    r"Feladat\s*:|Felel[őöo]s\s*:|Hat[áa]rid[őöo]\s*:|Napirend|\*\*\*|\d{1,2}\.\s|[a-hA-F][)\.]\s)",
    re.IGNORECASE,
)


def extract_meeting_submissions(meeting: dict) -> list[dict]:
    start_date = meeting["start_date"]
    content_pages = [p["text"] for p in meeting["pages"] if not p.get("is_cover")]
    full_text = "\n".join(content_pages)
    lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]

    submissions: list[dict] = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        m = ELOT_LINE_RE.match(ln)
        if not m:
            i += 1
            continue

        raw_rhs = m.group(1).strip()
        # Előző 2-3 sor a téma címe (kontextusnak pl. tárca nélküli miniszter feloldásához)
        title_ctx = " ".join(lines[max(0, i - 3) : i])

        # Megnézzük, átnyúlik-e az Előterjesztő felsorolása a következő sorra
        j = i + 1
        while j < len(lines) and j <= i + 2:
            nxt = lines[j]
            if STOP_NEXT_LINE_RE.match(nxt):
                break
            rhs_norm = strip_accents(raw_rhs)
            nxt_norm = strip_accents(nxt)
            continues = (
                raw_rhs.endswith((",", ";", "és", "-"))
                or rhs_norm.endswith(
                    (
                        "kozigazgatasi",
                        "kozigazgatasi es",
                        "igazsagugyi",
                        "nemzeti",
                        "emberi",
                        "eroforrasok",
                        "videkfejlesztesi",
                        "nemzetgazdasagi",
                        "fejlesztesi",
                        "miniszterelnokseget",
                        "vezeto",
                        "tarca",
                        "nelkuli",
                        "felelos",
                    )
                )
                or (
                    nxt[0].islower()
                    and any(
                        kw in nxt_norm
                        for kw in ("miniszter", "allamtitkar", "kormanybiztos", "biztos")
                    )
                )
            )
            if continues:
                raw_rhs = (raw_rhs + " " + nxt).strip()
                j += 1
            else:
                break

        # 'miniszter és ...' szétválasztása vesszővé (hogy a 'közigazgatási és igazságügyi' egyben maradjon)
        split_ready = re.sub(
            r"(miniszter[e]?|államtitkár[a]?|kormánybiztos|biztos)\s+és\s+",
            r"\1, ",
            raw_rhs,
            flags=re.IGNORECASE,
        )
        clauses = [c.strip() for c in re.split(r"[,;]", split_ready) if c.strip()]

        matched_roles: list[str] = []
        for cl in clauses:
            for r_code in classify_clause_to_role(cl):
                if r_code not in matched_roles:
                    matched_roles.append(r_code)

        # Ha vessző nélkül több tisztség csúszott egybe, a teljes sorra is lefuttatjuk
        if not matched_roles:
            matched_roles = classify_clause_to_role(raw_rhs)

        # Ha volt egyértelmű vessző (több tagmondat), de az egyik olvashatatlan volt, jelezzük, hogy nem egyéni
        has_multiple_clauses = len(clauses) >= 2 and any(
            len(strip_accents(c)) >= 6 for c in clauses[1:]
        )

        members: list[str] = []
        for r_code in matched_roles:
            m_key = map_role_to_member(r_code, start_date, title_ctx + " " + raw_rhs)
            if m_key not in members:
                members.append(m_key)

        if members:
            is_solo = (len(members) == 1) and not (has_multiple_clauses and len(matched_roles) > 1)
            submissions.append(
                {
                    "title_context": title_ctx[:180],
                    "raw_presenter": raw_rhs,
                    "members": members,
                    "is_solo": len(members) == 1,
                }
            )

        i = j

    return submissions


def load_meetings_data(ocr_path: Path | None = None) -> list[dict]:
    target = ocr_path or FULL_OCR_GZ
    if target.suffix == ".gz":
        with gzip.open(target, "rt", encoding="utf-8") as f:
            return json.load(f)
    return json.loads(target.read_text(encoding="utf-8"))


def main() -> None:
    meetings = load_meetings_data()
    print(f"[*] Betöltve {len(meetings)} kormányülés teljes OCR szövege.")

    structured_out: list[dict] = []
    # (meeting_idx, member_key) -> {"solo": int, "joint": int, "total": int}
    counts: dict[tuple[int, str], dict[str, int]] = defaultdict(
        lambda: {"solo": 0, "joint": 0, "total": 0}
    )
    member_totals: Counter[str] = Counter()
    member_solo_totals: Counter[str] = Counter()
    member_joint_totals: Counter[str] = Counter()

    total_subs = 0
    solo_subs = 0

    for m_idx, m in enumerate(meetings):
        subs = extract_meeting_submissions(m)
        total_subs += len(subs)
        for s in subs:
            if s["is_solo"]:
                solo_subs += 1
                mk = s["members"][0]
                counts[(m_idx, mk)]["solo"] += 1
                counts[(m_idx, mk)]["total"] += 1
                member_totals[mk] += 1
                member_solo_totals[mk] += 1
            else:
                for mk in s["members"]:
                    counts[(m_idx, mk)]["joint"] += 1
                    counts[(m_idx, mk)]["total"] += 1
                    member_totals[mk] += 1
                    member_joint_totals[mk] += 1

        structured_out.append(
            {
                "meeting_index": m_idx + 1,
                "year": m["year"],
                "date_label": m["date_label"],
                "start_date": m["start_date"],
                "end_date": m["end_date"],
                "title": m["title"],
                "submissions_count": len(subs),
                "submissions": subs,
            }
        )

    # Csak azokat a kormánytagokat vesszük fel külön sorként, akiknek volt legalább 1 előterjesztése
    active_members = [
        mk for mk, tot in member_totals.most_common() if tot > 0
    ]

    # Mátrix CSV kiírása (minden ülés × minden aktív kormánytag, hogy a 0-k és a hivatali idő is látsszon!)
    matrix_rows: list[dict] = []
    for m_idx, m in enumerate(meetings):
        s_date = m["start_date"]
        for mk in active_members:
            mdef = MEMBER_DEFS[mk]
            in_office = mdef["tenure_start"] <= s_date <= mdef["tenure_end"]
            c_dict = counts[(m_idx, mk)]
            matrix_rows.append(
                {
                    "meeting_index": m_idx + 1,
                    "year": m["year"],
                    "start_date": s_date,
                    "end_date": m["end_date"],
                    "date_label": m["date_label"],
                    "member_key": mk,
                    "person": mdef["person"],
                    "office": mdef["office"],
                    "member_label": mdef["short_label"],
                    "in_office": in_office,
                    "solo_count": c_dict["solo"],
                    "joint_count": c_dict["joint"],
                    "total_count": c_dict["total"],
                }
            )

    OUT_MATRIX_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_MATRIX_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(matrix_rows[0].keys()))
        w.writeheader()
        w.writerows(matrix_rows)

    summary_rows: list[dict] = []
    for mk in active_members:
        mdef = MEMBER_DEFS[mk]
        in_office_meetings = sum(
            1
            for m in meetings
            if mdef["tenure_start"] <= m["start_date"] <= mdef["tenure_end"]
        )
        summary_rows.append(
            {
                "member_key": mk,
                "person": mdef["person"],
                "office": mdef["office"],
                "member_label": mdef["short_label"],
                "tenure_start": mdef["tenure_start"],
                "tenure_end": mdef["tenure_end"],
                "meetings_in_office": in_office_meetings,
                "solo_total": member_solo_totals[mk],
                "joint_total": member_joint_totals[mk],
                "all_total": member_totals[mk],
            }
        )

    with OUT_SUMMARY_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        w.writeheader()
        w.writerows(summary_rows)

    OUT_STRUCTURED_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_STRUCTURED_JSON.write_text(
        json.dumps(structured_out, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(
        f"[✓] Kinyerve {total_subs} előterjesztés ({solo_subs} egyéni, "
        f"{total_subs - solo_subs} társ-előterjesztés)."
    )
    print("\nKormánytagonkénti összesítés (Egyéni | Közös | Összes):")
    for r in summary_rows:
        print(
            f"  {r['member_label']:52s}  egyéni={r['solo_total']:4d} | "
            f"közös={r['joint_total']:3d} | összes={r['all_total']:4d}  "
            f"({r['meetings_in_office']} ülésen hivatalban)"
        )


if __name__ == "__main__":
    main()
