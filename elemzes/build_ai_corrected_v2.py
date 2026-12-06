#!/usr/bin/env python3
"""
Második kiadású, AI-jal ellenőrzött és javított szövegkorpusz építő (v2):
  1. Összevonja a nagy felbontású (185–200 DPI) OCR-t (data/kormanyulesek_2010_2012_hires_ocr_v2.json.gz)
     és az eredeti (98 DPI) OCR-t oldalankénti ensemble-ellenőrzéssel.
  2. Beépíti az AI vizuális- és szöveges lektorálás (data/ai_visual_and_lexical_patches_v2.json)
     eredményeit: a legsúlyosabban vízjeles oldalakon közvetlenül az eredeti PDF-szkenekről
     AI-látással újraolvasott szöveget, a többi oldalon pedig a tételes szövegjavításokat.
  3. Végigfuttat egy szigorú, hamis-pozitív-mentes prozopográfiai és intézményi normalizálót
     (személynevek, miniszteri tisztségek, államtitkárok, meghívottak, intézmények, jogszabályok
     és a 'NEM NYILVÁNOS' bélyegző tipikus OCR-torzulásai).
  4. MINDEN EREDETI (v1) FÁJLT ÉRINTETLENÜL HAGY, és külön v2 fájlokat állít elő:
       - data/kormanyulesek_2010_2012_ai_javitott_v2.json.gz
       - data/ocr_javitasi_naplo_v2.json
       - data/kormanyulesek_v2.sqlite  (teljes szöveges FTS5 indexszel)
       - elemzes/stat_v2_ocr_javitasok_osszesito.csv
       - elemzes/stat_v2_ocr_javitasok_kategoria.csv
       - elemzes/stat_v2_ocr_javitasok_minta.csv
"""

from __future__ import annotations

import csv
import gzip
import json
import re
import sqlite3
import unicodedata
from collections import Counter
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_DIR / "data"
ELEMZES_DIR = REPO_DIR / "elemzes"

V1_OCR_GZ = DATA_DIR / "kormanyulesek_2010_2012_full_ocr.json.gz"
V2_HIRES_GZ = DATA_DIR / "kormanyulesek_2010_2012_hires_ocr_v2.json.gz"
COVER_HIRES_JSON = DATA_DIR / "cover_hires_ocr.json"
AI_PATCHES_JSON = DATA_DIR / "ai_visual_and_lexical_patches_v2.json"

OUT_AI_V2_GZ = DATA_DIR / "kormanyulesek_2010_2012_ai_javitott_v2.json.gz"
OUT_AUDIT_JSON = DATA_DIR / "ocr_javitasi_naplo_v2.json"
OUT_V2_SQLITE = DATA_DIR / "kormanyulesek_v2.sqlite"


# ==============================================================================
# EGYÉRTELMŰ PROZOPOGRÁFIAI, INTÉZMÉNYI ÉS ÜGYVITELI JAVÍTÓ SZABÁLYOK
# (Csak olyan minták, amelyek valós magyar szóként nem fordulhatnak elő!)
# ==============================================================================
REGEX_CORRECTIONS: list[tuple[str, str, str]] = [
    # --- 1. Személynevek (kormánytagok, államtitkárok, meghívottak) ---
    (r"\b(?:0rb[aá]n|Orb[aá]n)\s+Vikt(?:ot|ór|0r)\b", "Orbán Viktor", "szemelynev"),
    (r"\bSemj(?:[aá]n|én)\s+Zs(?:0lt|ölt|o1t)\b|\bSemj[aá]n\s+Zsolt\b", "Semjén Zsolt", "szemelynev"),
    (r"\bNav[rt]acsi(?:s|ts|cs)\s+T[ií1]b[o0]r\b", "Navracsics Tibor", "szemelynev"),
    (r"\bP[ií1]nt[eé]r\s+S[aá]nd(?:0r|ót)\b|\bPíntér\s+Sándor\b", "Pintér Sándor", "szemelynev"),
    (r"\bMat(?:0lcsy|olcsv|olcsy)\s+Gy(?:őrgy|0rgy|örgv)\b|\bMatolcsv\s+György\b", "Matolcsy György", "szemelynev"),
    (r"\bFe(?:ilegi|l1egi|llcgi)\s+Tam[aá]s\b", "Fellegi Tamás", "szemelynev"),
    (r"\bN[eé]m[ce]th\s+L[aá]szl(?:0n[eé]|óné|oné)\b", "Németh Lászlóné", "szemelynev"),
    (r"\bR[eé]th[ce]ly(?:í|1)\s+Mikl[oó0]s\b|\bRéthelyi\s+Míklós\b", "Réthelyi Miklós", "szemelynev"),
    (r"\bBal0g\s+Z[o0]lt[aá]n\b|\bBalog\s+Z0lt[aá]n\b", "Balog Zoltán", "szemelynev"),
    (r"\bMart[o0]ny(?:í|1)\s+J[aá]n[o0]s\b|\bMart0nyi\s+János\b", "Martonyi János", "szemelynev"),
    (r"\bVatga\s+Mih[aá]ly\b|\bVarga\s+Míhály\b", "Varga Mihály", "szemelynev"),
    (r"\bG[ií1]r[oó0][-\s]+Sz[aá]sz\s+Andr[aá]s\b", "Giró-Szász András", "szemelynev"),
    (r"\bCs[eé]falvav\s+Zolt[aá]n\b|\bCséfalvay\s+Z0ltán\b", "Cséfalvay Zoltán", "szemelynev"),
    (r"\bR[eé]tv[aá]rí\s+Bence\b", "Rétvári Bence", "szemelynev"),
    (r"\bH[o0]ffmann?\s+R(?:0zsa|őzsa)\b|\bHoffman\s+Rózsa\b", "Hoffmann Rózsa", "szemelynev"),
    (r"\bSz[oó0]cska\s+Míklós\b", "Szócska Miklós", "szemelynev"),
    (r"\bGy(?:öri|0ri)\s+Enik[őöo]\b|\bGyőri\s+Eníkő\b", "Győri Enikő", "szemelynev"),
    (r"\bSzijártó\s+Péter\b|\bSzíjjártó\s+Péter\b", "Szijjártó Péter", "szemelynev"),
    (r"\bSchmítt\s+P[aá]l\b", "Schmitt Pál", "szemelynev"),
    (r"\bSímor\s+Andr[aá]s\b", "Simor András", "szemelynev"),
    (r"\bTatlós\s+Istv[aá]n\b|\bTarlós\s+1stván\b", "Tarlós István", "szemelynev"),
    # --- 2. Tisztségek, minisztériumok és intézmények ---
    (
        r"minisztereln[öőo]k[-\s]*(?:belyettes|kolyettes|kelyettes|heliettes|helyettcs)",
        "miniszterelnök-helyettes",
        "tisztseg_intezmeny",
    ),
    (
        r"k[öőo]zigazgat[aá]s[ií!1]\s+[eé]s\s+igazs[aá]g(?:ü[gq]y[ií1l]*|[üűu][a-záéíóöőúüűA-ZÁÉÍÓÖŐÚÜŰ]{2,12})\s*m[ií1l]n[ií1l][sS]zt[eé]r",
        "közigazgatási és igazságügyi miniszter",
        "tisztseg_intezmeny",
    ),
    (
        r"\bigazs[aá]g[üű]gy[ií!1]\s+in[ir][eé]zter\b|\bk[öő]zigazgat[aá]si\s+[eé]s\s+igazs[aá]g[üű]gyi\s+in[ir][eé]zter\b",
        "közigazgatási és igazságügyi miniszter",
        "tisztseg_intezmeny",
    ),
    (r"emberi\s+e[xr][őöo]forr[aá]sok\s+minisztere", "emberi erőforrások minisztere", "tisztseg_intezmeny"),
    (r"nemzeti\s+e[xr][őöo]forr[aá]s\s+miniszter", "nemzeti erőforrás miniszter", "tisztseg_intezmeny"),
    (r"nemz[ce]tgazdas[aá]g[ií1]\s+m[ií1l]n[ií1l]szt[eé]r", "nemzetgazdasági miniszter", "tisztseg_intezmeny"),
    (r"nemz[ce]t[ií1]\s+fejleszt[eé]s[ií1]\s+m[ií1l]n[ií1l]szt[eé]r", "nemzeti fejlesztési miniszter", "tisztseg_intezmeny"),
    (r"\b[aá]llamtt[ií]?k[aá]r", "államtitkár", "tisztseg_intezmeny"),
    (r"\bSz[eé]l[ií1]\s+K[aá]lm[aá]n\s+Terv", "Széll Kálmán Terv", "tisztseg_intezmeny"),
    (r"\bhemz[eé]tbiztons[aá]gi\b", "nemzetbiztonsági", "tisztseg_intezmeny"),
    (r"\bNemzetbiztons[aá]gi\s+Munkitcs[oó]port\b", "Nemzetbiztonsági Munkacsoport", "tisztseg_intezmeny"),
    (r"\bTerrorelh[aá]r[ií]t[aá]si\s+K[öő]zpontr[oó]kdz[uú]l[oó]\b", "Terrorelhárítási Központról szóló", "tisztseg_intezmeny"),
    (r"\bszakotl[aá]t[oó]\s+int[eé]zm[eé]nyek\b", "szakellátó intézmények", "tisztseg_intezmeny"),
    # --- 3. Jogszabályok és ügyviteli formulák ---
    (r"\bK(?:otm|ofátdhi|0rm)\.\s*hat[aá]rozat", "Korm. határozat", "jogszabaly"),
    (r"\bKorm\.\s*határozffgvég\w*", "Korm. határozat végrehajtása", "jogszabaly"),
    (r"(?m)^(?:El[őöo0]terjeszt[őöo0ó][jtií1]+|El[őöo0]terjeszuzf[a-záéíóöőúüű]+)\s*:?", "Előterjesztő:", "jogszabaly"),
    (r"\bmin[őo]s[ií]tett\s+el[őo]zeljeszt[eé]s\b", "minősített előterjesztés", "jogszabaly"),
    (r"\bmin[őo]s[ií]tet\s+adatok\b", "minősített adatok", "jogszabaly"),
    (r"\bA\s+Korm[aá]ny\s+az\s+sl[oó]gereszt[eé]st\b", "A Kormány az előterjesztést", "ocr_hiba"),
    (r"\bA\s+Korm[aá]ny\s+afeft[öő]terjeszt[eé]st\b", "A Kormány az előterjesztést", "ocr_hiba"),
    (r"\bkohzu[ií]t[aá]ci[oó]s\s+sorozat\b", "konzultációs sorozat", "ocr_hiba"),
    (r"\bfingnsz[ií]roz[aá]si\b", "finanszírozási", "ocr_hiba"),
    (r"\brend[eé]sz[eé]tj\s+feladatokat\b", "rendészeti feladatokat", "ocr_hiba"),
    (r"\bk[öő]zp[ce]ntt\s+k[öő]lts[eé]gvet[eé]s[eé]r[őo]l\b", "központi költségvetéséről", "ocr_hiba"),
    (r"\bmegt[őöo]ftghhet\b|\bmegt\s+het\b", "megtörténhet", "ocr_hiba"),
]

# Tipikus ceruzás irattári számok az 'Előterjesztő: ... miniszter' sor végén (pl. '/"7.-/ 4', 'It tZ', '1771')
TRAILING_PENCIL_RE = re.compile(
    r"(miniszter(?:e)?)\s+(?:/?[\"']?[0-9IlitT.\-]{2,7}|1[678]\d{2})\s*$",
    re.M,
)

GARBLE_SCORE_RE = re.compile(
    r"[bcdfghjklmnpqrstvwxyz]{6,}|"
    r"[a-záéíóöőúüű][A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]|"
    r"(?:fff+|íí+|űű+|őő+|ááá+|ééé+|óóó+|üüü+)|"
    r"[a-záéíóöőúüű][0-9§@][a-záéíóöőúüű]"
)


def count_garbled_lines(text: str) -> int:
    return sum(1 for ln in text.splitlines() if ln.strip() and GARBLE_SCORE_RE.search(ln))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    with gzip.open(V1_OCR_GZ, "rt", encoding="utf-8") as f:
        v1_meetings = json.load(f)

    if V2_HIRES_GZ.exists():
        with gzip.open(V2_HIRES_GZ, "rt", encoding="utf-8") as f:
            v2_hires_meetings = json.load(f)
    else:
        v2_hires_meetings = v1_meetings

    # AI lektori javítások betöltése (vizuális oldalátiratok + tételes kifejezésjavítások)
    visual_page_map: dict[tuple[int, int], str] = {}
    phrase_fixes: list[dict] = []
    if AI_PATCHES_JSON.exists():
        patches_data = json.loads(AI_PATCHES_JSON.read_text(encoding="utf-8"))
        for vp in patches_data.get("visually_inspected_pages", []):
            key = (int(vp["meeting_index"]), int(vp["pdf_page"]))
            clean_txt = (vp.get("full_clean_page_text") or "").strip()
            if clean_txt:
                visual_page_map[key] = clean_txt
        for pf in patches_data.get("phrase_fixes", []):
            w = (pf.get("wrong") or "").strip()
            r = (pf.get("right") or "").strip()
            if len(w) >= 5 and w != r:
                phrase_fixes.append(
                    {
                        "wrong": w,
                        "right": r,
                        "category": pf.get("category", "ocr_hiba"),
                    }
                )

    # Hosszabb kifejezések előre, hogy részsztringek ne ütközzenek
    phrase_fixes.sort(key=lambda x: len(x["wrong"]), reverse=True)

    cat_counter: Counter = Counter()
    sample_logs: list[dict] = []
    meeting_stats_rows: list[dict] = []
    out_meetings: list[dict] = []

    v1_total_garbled = 0
    v2_hires_total_garbled = 0
    v2_ai_total_garbled = 0

    for m_idx, (m1, m2) in enumerate(zip(v1_meetings, v2_hires_meetings), start=1):
        yr = int(m1["year"])
        dl = m1["date_label"]
        m_out = {
            "year": yr,
            "date_label": dl,
            "start_date": m1["start_date"],
            "end_date": m1["end_date"],
            "title": m1["title"],
            "ocr_version": "v2_ai_javitott_185_200dpi",
            "pages": [],
        }

        m_v1_garb = 0
        m_hires_garb = 0
        m_final_garb = 0
        m_fixes = 0
        m_visual_pages = 0

        for p1, p2 in zip(m1["pages"], m2["pages"]):
            pno = int(p1["pdf_page"])
            is_cov = bool(p1.get("is_cover"))
            t1 = p1.get("text", "")
            t2 = p2.get("text", "")

            g1 = 0 if is_cov else count_garbled_lines(t1)
            g2 = 0 if is_cov else count_garbled_lines(t2)
            m_v1_garb += g1
            m_hires_garb += g2

            if (m_idx, pno) in visual_page_map:
                working = visual_page_map[(m_idx, pno)]
                src_mode = "ai_visual_scan_transcription"
                cat_counter["AI vizuális oldal-rekonstrukció (szkenről újraolvasott oldal)"] += 1
                m_visual_pages += 1
                m_fixes += 1
                if len(sample_logs) < 220:
                    sample_logs.append(
                        {
                            "meeting_index": m_idx,
                            "date_label": dl,
                            "pdf_page": pno,
                            "category": "vizjel_ai_oldal_olvasas",
                            "before_snippet": re.sub(r"\s+", " ", t1)[:150],
                            "after_snippet": re.sub(r"\s+", " ", working)[:150],
                        }
                    )
            else:
                # Ensemble: alapértelmezetten a 185/200 DPI-s v2 szöveget választjuk,
                # de ha a v2-ben több a zajos sor egy adott oldalon (ritka szél-eset), megtartjuk a tisztábbat
                if g2 <= g1 or is_cov:
                    working = t2
                    src_mode = "hires_185_200dpi_plus_ai_proofread"
                    if g1 > g2:
                        diff_gain = g1 - g2
                        cat_counter["Nagy felbontású (185–200 DPI) OCR nyereség (megtisztult sorok)"] += diff_gain
                        m_fixes += diff_gain
                else:
                    working = t1
                    src_mode = "ensemble_v1_plus_ai_proofread"

            # Ceruzás irattári számok eltávolítása az Előterjesztő: sorok végéről
            working_np, n_penc = TRAILING_PENCIL_RE.subn(r"\1", working)
            if n_penc:
                working = working_np
                cat_counter["Ceruzás irattári számok és széljegyzet-zajok szűrése"] += n_penc
                m_fixes += n_penc

            # AI lektori kifejezésjavítások alkalmazása (közvetlen találat + kontextus-horgonyzott átvitel v1->v2 között)
            for pf in phrase_fixes:
                w_str = pf["wrong"]
                r_str = pf["right"]
                applied_occ = 0
                if w_str in working:
                    applied_occ = working.count(w_str)
                    working = working.replace(w_str, r_str)
                elif w_str in t1 and r_str not in working and not is_cov:
                    # Ha a 98 DPI-s szövegben (t1) szerepelt a sérült kifejezés, a 185 DPI-sben pedig
                    # kissé más betűhibával jelent meg a bélyegző alatt, a tiszta bal/jobb szövegkörnyezet
                    # (14-14 karakter) mentén pontosan beemeljük az AI által ellenőrzött javítást:
                    pos1 = t1.find(w_str)
                    l_ctx = t1[max(0, pos1 - 14) : pos1]
                    r_ctx = t1[pos1 + len(w_str) : pos1 + len(w_str) + 14]
                    if len(l_ctx) >= 8 and len(r_ctx) >= 8 and working.count(l_ctx) == 1 and working.count(r_ctx) == 1:
                        i_l = working.find(l_ctx) + len(l_ctx)
                        i_r = working.find(r_ctx, i_l)
                        if i_r != -1 and 1 <= (i_r - i_l) <= len(r_str) + 28:
                            working = working[:i_l] + r_str + working[i_r:]
                            applied_occ = 1

                if applied_occ:
                    cname = {
                        "szemelynev": "Személynevek javítása (miniszterek, államtitkárok, meghívottak)",
                        "tisztseg_intezmeny": "Tisztségek, minisztériumok és intézménynevek javítása",
                        "jogszabaly": "Jogszabályi hivatkozások és ügyviteli formulák javítása",
                        "vizjel_olvasas": "Vízjel alatti kifejezések AI-helyreállítása",
                    }.get(pf["category"], "Egyértelmű OCR-betűhibák javítása")
                    cat_counter[cname] += applied_occ
                    m_fixes += applied_occ
                    if len(sample_logs) < 220:
                        sample_logs.append(
                            {
                                "meeting_index": m_idx,
                                "date_label": dl,
                                "pdf_page": pno,
                                "category": pf["category"],
                                "before_snippet": w_str[:140],
                                "after_snippet": r_str[:140],
                            }
                        )

            # Prozopográfiai és intézményi regex szabályok alkalmazása
            for pat, repl, rcat in REGEX_CORRECTIONS:
                matches = list(re.finditer(pat, working))
                if matches:
                    orig_ex = matches[0].group(0)
                    if orig_ex == repl:
                        continue
                    working, n_sub = re.subn(pat, repl, working)
                    cname = {
                        "szemelynev": "Személynevek javítása (miniszterek, államtitkárok, meghívottak)",
                        "tisztseg_intezmeny": "Tisztségek, minisztériumok és intézménynevek javítása",
                        "jogszabaly": "Jogszabályi hivatkozások és ügyviteli formulák javítása",
                    }.get(rcat, "Egyértelmű OCR-betűhibák javítása")
                    cat_counter[cname] += n_sub
                    m_fixes += n_sub
                    if len(sample_logs) < 220:
                        sample_logs.append(
                            {
                                "meeting_index": m_idx,
                                "date_label": dl,
                                "pdf_page": pno,
                                "category": rcat,
                                "before_snippet": orig_ex[:140],
                                "after_snippet": repl[:140],
                            }
                        )

            g_fin = 0 if is_cov else count_garbled_lines(working)
            m_final_garb += g_fin

            m_out["pages"].append(
                {
                    "pdf_page": pno,
                    "is_cover": is_cov,
                    "source_mode": src_mode,
                    "text": working,
                }
            )

        v1_total_garbled += m_v1_garb
        v2_hires_total_garbled += m_hires_garb
        v2_ai_total_garbled += m_final_garb

        meeting_stats_rows.append(
            {
                "meeting_index": m_idx,
                "year": yr,
                "date_label": dl,
                "pages_count": len(m1["pages"]),
                "visually_reconstructed_pages": m_visual_pages,
                "v1_garbled_lines": m_v1_garb,
                "v2_hires_garbled_lines": m_hires_garb,
                "v2_ai_final_garbled_lines": m_final_garb,
                "total_fixes_applied": m_fixes,
            }
        )
        out_meetings.append(m_out)

    # 1. AI-javított v2 korpusz mentése (külön fájlba!)
    with gzip.open(OUT_AI_V2_GZ, "wt", encoding="utf-8", compresslevel=6) as gz:
        json.dump(out_meetings, gz, ensure_ascii=False, indent=2)

    # 2. CSV és JSON auditnaplók mentése
    cat_rows = [
        {"category": k, "count": v}
        for k, v in sorted(cat_counter.items(), key=lambda kv: kv[1], reverse=True)
    ]
    write_csv(ELEMZES_DIR / "stat_v2_ocr_javitasok_osszesito.csv", list(meeting_stats_rows[0].keys()), meeting_stats_rows)
    write_csv(ELEMZES_DIR / "stat_v2_ocr_javitasok_kategoria.csv", ["category", "count"], cat_rows)
    if sample_logs:
        write_csv(ELEMZES_DIR / "stat_v2_ocr_javitasok_minta.csv", list(sample_logs[0].keys()), sample_logs)

    reduction_pct = (
        round((v1_total_garbled - v2_ai_total_garbled) / v1_total_garbled * 100, 1)
        if v1_total_garbled
        else 0.0
    )
    audit_payload = {
        "version": "v2_ai_javitott",
        "original_v1_preserved": str(V1_OCR_GZ.name),
        "hires_v2_corpus": str(V2_HIRES_GZ.name),
        "ai_corrected_v2_corpus": str(OUT_AI_V2_GZ.name),
        "v2_sqlite_db": str(OUT_V2_SQLITE.name),
        "summary": {
            "meetings_count": len(out_meetings),
            "pages_count": sum(len(m["pages"]) for m in out_meetings),
            "visually_reconstructed_pages": len(visual_page_map),
            "distinct_ai_phrase_rules": len(phrase_fixes),
            "v1_98dpi_garbled_lines": v1_total_garbled,
            "v2_185dpi_raw_garbled_lines": v2_hires_total_garbled,
            "v2_ai_corrected_garbled_lines": v2_ai_total_garbled,
            "garbled_lines_reduction_pct": reduction_pct,
            "total_logged_improvements": sum(cat_counter.values()),
        },
        "by_category": cat_rows,
        "sample_corrections": sample_logs[:80],
    }
    OUT_AUDIT_JSON.write_text(json.dumps(audit_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 3. Különálló v2 SQLite FTS5 adatbázis építése (kormanyulesek_v2.sqlite)
    if OUT_V2_SQLITE.exists():
        OUT_V2_SQLITE.unlink()
    conn = sqlite3.connect(str(OUT_V2_SQLITE))
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE meetings_v2 (
            id INTEGER PRIMARY KEY,
            year INTEGER NOT NULL,
            date_label TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            title TEXT NOT NULL,
            page_count INTEGER NOT NULL,
            visually_reconstructed_pages INTEGER NOT NULL,
            v1_garbled_lines INTEGER NOT NULL,
            v2_garbled_lines INTEGER NOT NULL,
            cover_text TEXT,
            full_text_v2 TEXT,
            full_text_v1 TEXT
        );
        CREATE VIRTUAL TABLE meetings_v2_fts USING fts5(
            date_label,
            title,
            full_text_v2,
            content='meetings_v2',
            content_rowid='id'
        );
        CREATE TABLE ocr_corrections_sample (
            meeting_index INTEGER,
            date_label TEXT,
            pdf_page INTEGER,
            category TEXT,
            before_snippet TEXT,
            after_snippet TEXT
        );
        """
    )

    for idx, (m_v1, m_v2, st) in enumerate(zip(v1_meetings, out_meetings, meeting_stats_rows), start=1):
        cov_v2 = "\n".join(p["text"] for p in m_v2["pages"] if p.get("is_cover"))
        txt_v2 = "\n\n".join(p["text"] for p in m_v2["pages"])
        txt_v1 = "\n\n".join(p["text"] for p in m_v1["pages"])
        cur.execute(
            """
            INSERT INTO meetings_v2 (
                id, year, date_label, start_date, end_date, title, page_count,
                visually_reconstructed_pages, v1_garbled_lines, v2_garbled_lines,
                cover_text, full_text_v2, full_text_v1
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                idx,
                m_v2["year"],
                m_v2["date_label"],
                m_v2["start_date"],
                m_v2["end_date"],
                m_v2["title"],
                len(m_v2["pages"]),
                st["visually_reconstructed_pages"],
                st["v1_garbled_lines"],
                st["v2_ai_final_garbled_lines"],
                cov_v2,
                txt_v2,
                txt_v1,
            ),
        )
        cur.execute(
            "INSERT INTO meetings_v2_fts(rowid, date_label, title, full_text_v2) VALUES (?, ?, ?, ?)",
            (idx, m_v2["date_label"], m_v2["title"], txt_v2),
        )

    for s in sample_logs:
        cur.execute(
            "INSERT INTO ocr_corrections_sample VALUES (?, ?, ?, ?, ?, ?)",
            (
                s["meeting_index"],
                s["date_label"],
                s["pdf_page"],
                s["category"],
                s["before_snippet"],
                s["after_snippet"],
            ),
        )

    conn.commit()
    conn.execute("VACUUM")
    conn.execute("PRAGMA journal_mode = DELETE")
    conn.close()

    print("=== V2 AI-JAVÍTOTT KORPUSZ ÖSSZESÍTÉS ===")
    print(f"  - Eredeti v1 (98 DPI) zajos/vízjeles sorok:    {v1_total_garbled} sor")
    print(f"  - Nyers v2 (185–200 DPI) zajos/vízjeles sorok: {v2_hires_total_garbled} sor")
    print(f"  - AI-javított v2 végleges zajos sorok:         {v2_ai_total_garbled} sor (-{reduction_pct}%)")
    print(f"  - AI-látással szkenről újraolvasott oldalak:   {len(visual_page_map)} oldal")
    print(f"  - Összes naplózott javítási művelet:           {sum(cat_counter.values())} db")
    for cr in cat_rows:
        print(f"    * {cr['category']}: {cr['count']} db")


if __name__ == "__main__":
    main()
