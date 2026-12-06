#!/usr/bin/env python3
"""
Mélyelemzési adatkinyerő szkript a 2010–2012-es teljes szöveges OCR korpuszhoz (126 kormányülés).
Előállítja mind a 6 kért elemzési dimenzió strukturált CSV tábláit az R (ggplot2 + viridis)
vizualizációkhoz és a későbbi GitHub Pages dashboardhoz / MCP szerverhez:

  1A. stat_1a_temakorok.csv        – Szakterületi / kulcstéma megoszlás negyedévenként és évenként
  1B. stat_1b_dontestipusok.csv    – Döntéstípusok megoszlása negyedévenként és évenként
  2A. stat_2a_tarcak_aktivitas.csv – Minisztériumi előterjesztési és egyeztetési aktivitás
      stat_2a_tarcakozi_matrix.csv – Tárca × Tárca közös előterjesztési és egyeztetési mátrix
  2B. stat_2b_jelenlet_idotartam.csv – Ülések időtartama (kezdés, végzés, óraszám), jelenlévők, meghívottak
  3A. stat_3a_kiemelt_ugyek.csv    – Kiemelt pénzügyi és intézményi reformügyek idővonala
  3B. stat_3b_honap_ev_hoterkep.csv – Hónap × Év intenzitási hőtérkép (ülésszám, témaszám, oldalszám)
"""

from __future__ import annotations

import csv
import gzip
import itertools
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from elemzes.extract_presenters import classify_clause_to_role, strip_accents
from elemzes.ocr_edition import get_edition_paths

EDITION, FULL_OCR_GZ, ELEMZES_DIR, _, _, _ = get_edition_paths()
REPO_DIR = Path(__file__).resolve().parent.parent
TEMAK_CSV = ELEMZES_DIR / "kormanyulesek_2010_2012_temak.csv"


ROLE_TO_MINISTRY: dict[str, str] = {
    "ROLE_KIM": "KIM (Közigazgatás és Igazságügy)",
    "ROLE_NGM": "NGM (Nemzetgazdaság)",
    "ROLE_NFM": "NFM (Nemzeti Fejlesztés)",
    "ROLE_BM": "BM (Belügy)",
    "ROLE_EROF": "NEFMI / EMMI (Erőforrások)",
    "ROLE_VM": "VM (Vidékfejlesztés)",
    "ROLE_KUM": "KÜM (Külügy)",
    "ROLE_HM": "HM (Honvédelem)",
    "ROLE_ME_AT": "Miniszterelnökség / Tárca nélk.",
    "ROLE_TNM": "Miniszterelnökség / Tárca nélk.",
    "ROLE_MEH": "Miniszterelnökség / Tárca nélk.",
    "ROLE_PM": "Miniszterelnökség / Tárca nélk.",
    "ROLE_OTHER": "Kormánybiztosok / egyéb",
}

MINISTRY_SHORT: dict[str, str] = {
    "KIM (Közigazgatás és Igazságügy)": "KIM",
    "NGM (Nemzetgazdaság)": "NGM",
    "NFM (Nemzeti Fejlesztés)": "NFM",
    "BM (Belügy)": "BM",
    "NEFMI / EMMI (Erőforrások)": "NEFMI/EMMI",
    "VM (Vidékfejlesztés)": "VM",
    "KÜM (Külügy)": "KÜM",
    "HM (Honvédelem)": "HM",
    "Miniszterelnökség / Tárca nélk.": "ME / TNM",
}

# 1A. Szakterületek kulcsszó-mintázatai (ékezetmentes kisbetűs szövegre)
POLICY_DOMAINS: list[tuple[str, list[tuple[str, int]]]] = [
    (
        "Válságkezelés (árvíz, vörösiszap)",
        [
            (r"vorosiszap|kolontar|devecser|ajka", 5),
            (r"arviz|belviz|felsozsolca|sajoecseg|gatbiztonsag|vizugyi\s+vedekez", 4),
            (r"veszelyhelyzet|vis\s+maior|katasztrofa|elemi\s+kar|rendkivuli\s+idojaras| rendkivuli\s+hideg", 3),
        ],
    ),
    (
        "EU-elnökség, kül- és nemzetpolitika",
        [
            (r"unios\s+elnokseg|eu\s+elnokseg|magyar\s+elnokseg|ektb", 4),
            (r"europai\s+tanacs|europai\s+bizottsag|kulpolitika|nagykovet|konzuli|ketoldalu", 3),
            (r"hataron\s+tuli|nemzetpolitika|egyszerusitett\s+honositas|bethlen\s+gabor|kmkf", 4),
            (r"nemzetkozi\s+szerzodes|megallapodas\s+kihirdetese", 2),
        ],
    ),
    (
        "Gazdaság, költségvetés és adók",
        [
            (r"koltsegvetes|ado|jarulek|szja|\bafa\b|tranzakcios\s+ado|bankado|kulonado", 4),
            (r"allamadossag|konvergencia|tulzott\s+hiany|\bedp\b|szell\s+kalman", 4),
            (r"devizahitel|vegtorlesztes|arfolyamgat|eszkozkezelo|magannyugdij|nyugdijpenztar", 4),
            (r"valutaalap|\bimf\b|jegybank|\bmnb\b|penzugyi|hitelintezet|biztosito|szerencsejatek|vam", 3),
            (r"gazdasagi|versenykepesseg|munkahelyvedelmi", 2),
        ],
    ),
    (
        "Államigazgatás és alkotmányozás",
        [
            (r"alaptorveny|alkotmany|sarkalatos|valasztas", 5),
            (r"kormanyhivatal|jarasi?\s+hivatal|\bjarasok\b|teruleti\s+allamigazgatas", 4),
            (r"kozalapitvany|hatterintezmeny|letszamcsokkentes|kozszolgalat|kormanytisztviselo", 4),
            (r"polgari\s+torvenykonyv|bunteto\s+torvenykonyv|birosag|ugyeszseg|igazsagugy|jogsegely", 3),
            (r"onkormanyzat|kozigazgatas|kormanybiztos", 2),
        ],
    ),
    (
        "Oktatás, egészségügy és szociális ügyek",
        [
            (r"felsooktatas|kozneveles|iskola|egyetem|hallgatoi|diakhitel|klebelsberg|pedagogus|osztondij", 4),
            (r"egeszsegugy|korhaz|gyogyszer|betegellatas|mentoszolgalat|nepegeszsegugy|antsz", 4),
            (r"nyugdij|szocialis|csalad|gyermekvedelem|fogyatekos|megvaltozott\s+munkakepesseg", 3),
            (r"foglalkoztatas|kozfoglalkoztatas|kozmunka|munka\s+torvenykonyve", 3),
            (r"kultura|filmi?par|muzeum|szinhaz|muveszet|egyhaz|sport|olimpia", 3),
        ],
    ),
    (
        "Fejlesztés, vagyon, közlekedés és energia",
        [
            (r"szechenyi\s+terv|kohezios\s+alap|regionalis\s+fejlesztesi|europai\s+szocialis\s+alap|palyazat", 3),
            (r"\bmav\b|\bbkv\b|vasut|autopalya|kozlekedes|repuloter|malev|utfejlesztes|mobil\s+fizetes", 4),
            (r"energia|energetika|foldgaz|villamos|paks|atomeromu|rezsi|tavho", 4),
            (r"allami\s+vagyon|vagyonpolitika|tulajdonba\s+adas|koncesszio|infokommunikacio| posta", 3),
        ],
    ),
    (
        "Mezőgazdaság, vidék és környezet",
        [
            (r"mezogazdasag|agrar|videkfejlesztes|foldhasznalat|birtokpolitika|elelmiszer|allatjolet", 4),
            (r"nemzeti\s+park|erdo|kornyezet|hulladek|zold\s+beruhazasi|\bzbr\b|vizikozmu|csatornazas", 3),
        ],
    ),
    (
        "Belbiztonság és honvédelem",
        [
            (r"rendorseg|buntetes-vegrehajtas|bunmegelozes|közbiztonsag|kozbiztonsag|hatarorizet|schengen|migracio|menekult", 4),
            (r"honvedseg|honvedelmi|katonai|\bnato\b|misszio|fegyveres", 4),
        ],
    ),
]


# 3A. Kiemelt politikai, pénzügyi és intézményi ügyek (2010–2012 teljes történelmi ív)
FLAGSHIP_TOPICS: list[tuple[str, str]] = [
    (
        "Oktatás (KLIK, felsőoktatási keretek, diákhitel)",
        r"felsooktatas|hallgatoi\s+szerzodes|letszamkeret|diakhitel|klebelsberg|\bklik\b|kozneveles",
    ),
    (
        "Közalapítványok és háttérintézmények átalakítása",
        r"kozalapitvany|hatterintezmeny|alapitvanyok\s+felulvizsgalata|alapitvany\s+megszuntet",
    ),
    (
        "Kormányhivatalok és járási rendszer",
        r"kormanyhivatal|jarasi\s+hivatal|\bjarasok\b|\bjarasi\b|teruleti\s+allamigazgatas",
    ),
    (
        "Önkormányzati rendszer és adósságrendezés",
        r"onkormanyzati\s+rendszer|magyarorszag\s+helyi\s+onkormanyzat|onkormanyzatok\s+adossag|onkormanyzati\s+feladat",
    ),
    (
        "Alaptörvény, Alkotmánybíróság és sarkalatos tv.",
        r"alaptorveny|alkotmanyozas|alkotmanybirosag|sarkalatos\s+torveny|uj\s+alkotmany",
    ),
    (
        "Széll Kálmán Terv, EDP és adósságcsökkentés",
        r"szell\s+kalman|strukturaatalakitas|allamadossag|konvergencia\s*program|tulzott\s+hiany|\bedp\b",
    ),
    (
        "Magyar EU-elnökség (Duna- és romastratégia)",
        r"unios\s+elnokseg|eu-elnokseg|magyar\s+elnokseg|duna\s*-?\s*strategia|romastrategia|tarsadalmi\s+felzarkozas",
    ),
    (
        "Devizahitelesek, végtörlesztés, Eszközkezelő",
        r"devizahitel|vegtorlesztes|arfolyamgat|eszkozkezelo|devizaalapu|kilakoltat",
    ),
    (
        "EU kötelezettségszegések (MNB, bírák, adatvédelem)",
        r"kotelezettsegszeges|jegybanktorveny|magyar\s+nemzeti\s+bankrol|birak\s+nyugdij|adatvedelmi\s+hatosag|\bnaih\b|informacios\s+onrendelkezes",
    ),
    (
        "Magánnyugdíjpénztári rendszer átalakítása",
        r"magannyugdij|nyugdijpenztar|adossagcsokkento\s+alap|nyugdijreform",
    ),
    (
        "Kettős állampolgárság és honosítás",
        r"honositas|kettos\s+allampolgarsag|allampolgarsagi\s+torveny|hataron\s+tuli\s+magyar",
    ),
    (
        "IMF / EU hiteltárgyalások és pénzügyi védőháló",
        r"valutaalap|\bimf\b|elovigyazatossagi\s+hitel|penzugyi\s+szervezetekkel",
    ),
    (
        "Ágazati különadók, bankadó és tranzakciós adó",
        r"kulonado|bankado|valsagado|tranzakcios\s+ado|tavkozlesi\s+ado|energiaado",
    ),
    (
        "Médiatörvény és médiaigazgatás (NMHH)",
        r"mediatorveny|mediaszolgaltat|tomegtajekoztatas|\bnmhh\b|mediahatosag",
    ),
    (
        "Választási rendszer és választójogi törvény",
        r"valasztojog|valasztasi\s+rendszer|orszaggyulesi\s+kepviselok\s+valasztas|valasztokerulet",
    ),
]


ITEM_START_RE = re.compile(
    r"^(?:(\d{1,2})\.\s+[A-ZÁÉÍÓÖŐÚÜŰ]|([a-h])\)\s+[A-ZÁÉÍÓÖŐÚÜŰ]|([A-F])[)\.]\s+(?!Korm[áa]ny)[A-ZÁÉÍÓÖŐÚÜŰ])"
)
ELOT_RE = re.compile(
    r"^\s*[EF]l[őöoŐÖO0óÓűú]?terjeszt[őöoŐÖO0óÓ](?!\s*[eé]s|\s*ek)\s*[:;.,-]?\s*(.*)$",
    re.IGNORECASE,
)


def quarter_label(start_date: str) -> str:
    y, m, _ = start_date.split("-")
    q = (int(m) - 1) // 3 + 1
    return f"{y} Q{q}"


def split_into_agenda_blocks(meeting: dict) -> list[str]:
    body = "\n".join(p["text"] for p in meeting["pages"] if not p.get("is_cover"))
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    blocks: list[list[str]] = []
    cur: list[str] = []

    for ln in lines:
        if ln.startswith("***"):
            if cur:
                blocks.append(cur)
                cur = []
            continue
        if ITEM_START_RE.match(ln):
            # Ha az előző blokkban már volt érdemi tartalom (nem csak egy üres főcím mint "1."), új blokkot nyitunk
            if cur and len(" ".join(cur)) > 110:
                blocks.append(cur)
                cur = [ln]
            else:
                cur.append(ln)
        else:
            cur.append(ln)
    if cur:
        blocks.append(cur)

    # Csak azokat a blokkokat tartjuk meg, amelyek valódi napirendi pontok (van bennük Előterjesztő vagy döntési mondat)
    valid_blocks: list[str] = []
    for b in blocks:
        txt = "\n".join(b)
        norm = strip_accents(txt)
        if re.search(
            r"eloterjeszto|a\s+kormany\s+(az\s+eloterjesztest|a\s+jelentest|a\s+kerdest|dontott|megtargyalta|tudomasul)",
            norm,
        ):
            valid_blocks.append(txt)
    return valid_blocks


def classify_domain(block_text: str, presenter_roles: list[str]) -> str:
    norm = strip_accents(block_text[:650])  # A cím és az első bekezdés súlya a meghatározó
    best_dom = None
    best_sc = 0
    for dom_name, patterns in POLICY_DOMAINS:
        sc = 0
        for pat, weight in patterns:
            hits = len(re.findall(pat, norm))
            if hits:
                sc += weight * min(hits, 2)
        if sc > best_sc:
            best_sc = sc
            best_dom = dom_name

    if best_dom and best_sc >= 2:
        return best_dom

    # Tartalék besorolás az előterjesztő minisztérium szakterülete alapján, ha a cím erősen vízjelezett volt
    if "ROLE_NGM" in presenter_roles:
        return "Gazdaság, költségvetés és adók"
    if "ROLE_EROF" in presenter_roles:
        return "Oktatás, egészségügy és szociális ügyek"
    if "ROLE_NFM" in presenter_roles:
        return "Fejlesztés, vagyon, közlekedés és energia"
    if "ROLE_VM" in presenter_roles:
        return "Mezőgazdaság, vidék és környezet"
    if "ROLE_BM" in presenter_roles or "ROLE_HM" in presenter_roles:
        return "Belbiztonság és honvédelem"
    if "ROLE_KUM" in presenter_roles or "ROLE_TNM" in presenter_roles:
        return "EU-elnökség, kül- és nemzetpolitika"
    return "Államigazgatás és alkotmányozás"


def classify_decision(block_text: str) -> str:
    norm = strip_accents(block_text)
    if re.search(
        r"nem\s+t[a]?rgyalta|levette\s+a\s+napirend|elnapol|visszavonta|nem\s+fogadta\s+el|elvetette|elutasit",
        norm,
    ):
        return "Levette / elnapolta / nem fogadta el"
    if re.search(r"ket\s+ules[e]?\s+kozott", norm):
        return "Két ülés között kiadható (utóegyeztetéssel)"
    if re.search(
        r"azz[a]?l\s+fogadta\s+el|elfogad[a-z]*\s+azzal|modositas[a-z]*\s+elfogad|"
        r"pontositas[a-z]*\s+elfogad|kiegeszites[a-z]*\s+elfogad|mellett\s+elfogad|feltetel[a-z]*\s+elfogad",
        norm,
    ):
        return "Módosítással / feltétellel fogadta el"
    if re.search(r"elfogad|fogadta\s+el|jovahagyta", norm) and not re.search(
        r"jovahagyolag\s+tudomasul", norm
    ):
        return "Módosítás nélkül elfogadta"
    return "Megvitatta / tudomásul vette"


TIME_INTERVAL_RE = re.compile(
    r"(\d{1,2})\s*[óo0]r[áa]?(?:t[óoöő]l|\s*(\d{1,2})\s*perct[őöoó]l)"
    r"\s*(m[áa]snap\s*)?"
    r"(\d{1,2})\s*[óo0]r[áa]?(?:ig|\s*(\d{1,2})\s*percig)",
    re.IGNORECASE,
)


def parse_cover_duration_and_attendance(meeting: dict) -> dict:
    cov_pages = [p["text"] for p in meeting["pages"] if p.get("is_cover")]
    cov = "\n".join(cov_pages)
    lines = [ln.strip() for ln in cov.splitlines() if ln.strip()]

    # 1. Jelenlévők és résidő-megkötések számlálása a 'Jelen voltak:' és a lábjegyzet között
    in_att = False
    attendees = 0
    partial_attendees = 0
    for ln in lines:
        norm = strip_accents(ln)
        if re.search(r"jelen\s+voltak|jelen\s+v", norm):
            in_att = True
            continue
        if in_att:
            if re.search(r"kormanyules.*tartott|\ba\s+kormanyules\b", norm):
                break
            if len(norm) >= 8 and not norm.startswith(
                ("allamtitkara", "miniszter", "es igazsagugyi", "felelos allamtitkara", "strategiaert")
            ):
                if ln[0].isupper():
                    attendees += 1
            if re.search(r"oratol|oraig|perctol|percig|\bmajd\b", norm):
                partial_attendees += 1

    if attendees < 4:
        for ln in lines:
            norm = strip_accents(ln)
            if re.search(
                r"orban\s+viktor|semjen|navracsics|pinter|martonyi|matolcsy|rethelyi|balog|fellegi|"
                r"nemeth\s+laszlone|fazekas|hende|varga\s+mihaly|lazar\s+janos|szijjarto|kovacs\s+zoltan|giro",
                norm,
            ):
                attendees += 1

    foot_matches = list(re.finditer(r"Korm[áa]ny[üuű]l[ée]s", cov, flags=re.IGNORECASE))
    foot_txt = " ".join(cov[foot_matches[-1].start() :].splitlines()) if foot_matches else ""

    intervals: list[tuple[float, float]] = []
    for m in TIME_INTERVAL_RE.finditer(foot_txt):
        h1 = int(m.group(1))
        m1 = int(m.group(2) or 0)
        is_next_day = bool(m.group(3))
        h2 = int(m.group(4))
        m2 = int(m.group(5) or 0)

        if h1 > 23 or m1 > 59 or m2 > 59:
            continue
        start_h = h1 + m1 / 60.0
        end_h = h2 + m2 / 60.0
        if is_next_day:
            end_h += 24.0
        elif end_h < start_h:
            if h2 + 10 > h1 and h2 + 10 <= 23:
                end_h = (h2 + 10) + m2 / 60.0
            elif h2 <= 3:
                end_h = (h2 + 24) + m2 / 60.0

        dur = end_h - start_h
        if 0.25 <= dur <= 18.0:
            intervals.append((start_h, end_h))

    body_txt = "\n".join(p["text"] for p in meeting["pages"] if not p.get("is_cover"))
    invited_cnt = len(re.findall(r"megh[íi]vott", body_txt, re.IGNORECASE))

    is_multi = meeting["start_date"] != meeting["end_date"]
    total_hours = sum(e - s for s, e in intervals) if intervals else None
    first_start = intervals[0][0] if intervals else None
    last_end = max(e for _, e in intervals) if intervals else None
    if total_hours is not None and not is_multi and last_end is not None and first_start is not None:
        if last_end > first_start:
            total_hours = min(total_hours, last_end - first_start)

    return {
        "attendees_count": max(attendees, 5),
        "partial_attendees": partial_attendees,
        "invited_mentions": invited_cnt,
        "has_duration": bool(intervals),
        "duration_hours": round(total_hours, 2) if total_hours is not None else "",
        "start_hour": round(first_start, 2) if first_start is not None else "",
        "end_hour": round(last_end, 2) if last_end is not None else "",
        "late_evening": bool(last_end is not None and last_end >= 19.0),
    }


def extract_block_roles(block_text: str) -> list[str]:
    lines = [ln.strip() for ln in block_text.splitlines() if ln.strip()]
    roles: list[str] = []
    for idx, ln in enumerate(lines):
        m = ELOT_RE.match(ln)
        if m:
            rhs = m.group(1)
            if idx + 1 < len(lines) and lines[idx + 1][:1].islower():
                rhs += " " + lines[idx + 1]
            rhs = re.sub(
                r"(miniszter[e]?|államtitkár[a]?|kormánybiztos|biztos)\s+és\s+",
                r"\1, ",
                rhs,
                flags=re.IGNORECASE,
            )
            for cl in re.split(r"[,;]", rhs):
                for r in classify_clause_to_role(cl):
                    if r not in roles:
                        roles.append(r)
    return roles


def main() -> None:
    with gzip.open(FULL_OCR_GZ, "rt", encoding="utf-8") as f:
        meetings = json.load(f)

    temak_by_date: dict[tuple[int, str], int] = {}
    with TEMAK_CSV.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            temak_by_date[(int(r["year"]), r["date_label"])] = int(r["topics_count"])

    # Gyűjtőstruktúrák
    domain_q_counts: Counter[tuple[int, str, str]] = Counter()
    decision_q_counts: Counter[tuple[int, str, str]] = Counter()

    ministry_stats: dict[str, dict[str, int]] = defaultdict(
        lambda: {"solo": 0, "joint": 0, "debate_followup": 0, "total": 0}
    )
    pair_counts: Counter[tuple[str, str]] = Counter()

    attendance_rows: list[dict] = []
    flagship_rows: list[dict] = []
    month_agg: dict[tuple[int, int], dict[str, int]] = defaultdict(
        lambda: {"meetings": 0, "topics": 0, "submissions": 0, "pages": 0}
    )

    total_blocks = 0
    for m_idx, m in enumerate(meetings, start=1):
        yr = int(m["year"])
        s_date = m["start_date"]
        q_lbl = quarter_label(s_date)
        month_num = int(s_date.split("-")[1])

        blocks = split_into_agenda_blocks(m)
        total_blocks += len(blocks)

        # 1A, 1B, 2A blokkszintű elemzés
        for b_txt in blocks:
            roles = extract_block_roles(b_txt)
            dom = classify_domain(b_txt, roles)
            dec = classify_decision(b_txt)

            domain_q_counts[(yr, q_lbl, dom)] += 1
            decision_q_counts[(yr, q_lbl, dec)] += 1

            # Minisztériumok
            ministries = []
            for r in roles:
                m_short = MINISTRY_SHORT.get(ROLE_TO_MINISTRY.get(r, ""), "")
                if m_short and m_short not in ministries:
                    ministries.append(m_short)

            norm_b = strip_accents(b_txt)
            has_debate_or_followup = bool(
                re.search(
                    r"egyeztetes|atdolgoz|ket\s+ulese?\s+kozott|megvitatta|elso\s+olvasat|feladat\s*:",
                    norm_b,
                )
            )

            if len(ministries) == 1:
                ms = ministries[0]
                ministry_stats[ms]["solo"] += 1
                ministry_stats[ms]["total"] += 1
                if has_debate_or_followup:
                    ministry_stats[ms]["debate_followup"] += 1
            elif len(ministries) >= 2:
                for ms in ministries:
                    ministry_stats[ms]["joint"] += 1
                    ministry_stats[ms]["total"] += 1
                    if has_debate_or_followup:
                        ministry_stats[ms]["debate_followup"] += 1
                for a, b in itertools.combinations(sorted(ministries), 2):
                    pair_counts[(a, b)] += 1

            # Ha egyéni előterjesztés volt, de a szövegben más miniszterrel való egyeztetést ír elő a Kormány
            if len(ministries) == 1 and has_debate_or_followup:
                src_m = ministries[0]
                for target_role, target_full in ROLE_TO_MINISTRY.items():
                    t_short = MINISTRY_SHORT.get(target_full, "")
                    if not t_short or t_short == src_m:
                        continue
                    # Ellenőrizzük, szerepel-e a másik tárca a döntési/feladat részben
                    body_after_elot = norm_b[120:]
                    role_pats = {
                        "KIM": r"kozigazgatasi\s+es\s+igazsagugyi",
                        "NGM": r"nemzetgazdasagi",
                        "NFM": r"nemzeti\s+fejlesztesi",
                        "BM": r"belugyminiszter",
                        "NEFMI/EMMI": r"(nemzeti|emberi)\s+eroforras",
                        "VM": r"videkfejlesztesi",
                        "KÜM": r"kulugyminiszter",
                        "HM": r"honvedelmi",
                    }
                    pat = role_pats.get(t_short)
                    if pat and re.search(pat, body_after_elot):
                        pair_key = tuple(sorted((src_m, t_short)))
                        pair_counts[pair_key] += 1

        # 2B. Jelenlét és időtartam
        att_info = parse_cover_duration_and_attendance(m)
        topics_cnt = temak_by_date.get((yr, m["date_label"]), len(blocks))
        attendance_rows.append(
            {
                "meeting_index": m_idx,
                "year": yr,
                "start_date": s_date,
                "date_label": m["date_label"],
                "is_multi_day": m["start_date"] != m["end_date"],
                "topics_count": topics_cnt,
                "pages_count": len(m["pages"]),
                **att_info,
            }
        )

        # 3A. Kiemelt pénzügyi és intézményi ügyek
        full_norm = strip_accents("\n".join(p["text"] for p in m["pages"] if not p.get("is_cover")))
        for topic_name, pat in FLAGSHIP_TOPICS:
            # Hány napirendi blokkban szerepel ÉS összesen hányszor említik az ülésen
            block_hits = sum(1 for b in blocks if re.search(pat, strip_accents(b)))
            raw_mentions = len(re.findall(pat, full_norm))
            if block_hits > 0 or raw_mentions > 0:
                flagship_rows.append(
                    {
                        "meeting_index": m_idx,
                        "year": yr,
                        "start_date": s_date,
                        "quarter": q_lbl,
                        "topic": topic_name,
                        "agenda_items_hitting": block_hits,
                        "mentions": raw_mentions,
                    }
                )

        # 3B. Hónap × Év hőtérkép aggregáció
        cell = month_agg[(yr, month_num)]
        cell["meetings"] += 1
        cell["topics"] += topics_cnt
        cell["submissions"] += len(blocks)
        cell["pages"] += len(m["pages"])

    # --- CSV-k kiírása ---
    ELEMZES_DIR.mkdir(parents=True, exist_ok=True)
    # 1A
    rows_1a = [
        {"year": yr, "quarter": q, "domain": dom, "count": cnt}
        for (yr, q, dom), cnt in sorted(domain_q_counts.items())
    ]
    with (ELEMZES_DIR / "stat_1a_temakorok.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["year", "quarter", "domain", "count"])
        w.writeheader()
        w.writerows(rows_1a)

    # 1B
    rows_1b = [
        {"year": yr, "quarter": q, "decision_type": dec, "count": cnt}
        for (yr, q, dec), cnt in sorted(decision_q_counts.items())
    ]
    with (ELEMZES_DIR / "stat_1b_dontestipusok.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["year", "quarter", "decision_type", "count"])
        w.writeheader()
        w.writerows(rows_1b)

    # 2A - Minisztériumi aktivitás + párhuzamos mátrix
    ordered_ministries = sorted(
        ministry_stats.keys(), key=lambda k: ministry_stats[k]["total"], reverse=True
    )
    rows_2a = [
        {
            "ministry": ms,
            "solo_count": ministry_stats[ms]["solo"],
            "joint_count": ministry_stats[ms]["joint"],
            "total_count": ministry_stats[ms]["total"],
            "debate_followup_count": ministry_stats[ms]["debate_followup"],
        }
        for ms in ordered_ministries
    ]
    with (ELEMZES_DIR / "stat_2a_tarcak_aktivitas.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_2a[0].keys()))
        w.writeheader()
        w.writerows(rows_2a)

    core_m = [m for m in ordered_ministries if m != "ME / TNM"][:8] + (
        ["ME / TNM"] if "ME / TNM" in ordered_ministries else []
    )
    rows_2a_mat = []
    for m1 in core_m:
        for m2 in core_m:
            if m1 == m2:
                val = 0
            else:
                key = tuple(sorted((m1, m2)))
                val = pair_counts[key]
            rows_2a_mat.append({"ministry_a": m1, "ministry_b": m2, "cooperations": val})
    with (ELEMZES_DIR / "stat_2a_tarcakozi_matrix.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["ministry_a", "ministry_b", "cooperations"])
        w.writeheader()
        w.writerows(rows_2a_mat)

    # 2B
    with (ELEMZES_DIR / "stat_2b_jelenlet_idotartam.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(attendance_rows[0].keys()))
        w.writeheader()
        w.writerows(attendance_rows)

    # 3A
    with (ELEMZES_DIR / "stat_3a_kiemelt_ugyek.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(flagship_rows[0].keys()))
        w.writeheader()
        w.writerows(flagship_rows)

    # 3B (minden év × 1..12 hónap)
    rows_3b = []
    for yr in (2010, 2011, 2012):
        for mn in range(1, 13):
            c = month_agg[(yr, mn)]
            avg_t = round(c["topics"] / c["meetings"], 1) if c["meetings"] > 0 else 0.0
            rows_3b.append(
                {
                    "year": yr,
                    "month": mn,
                    "meetings": c["meetings"],
                    "topics": c["topics"],
                    "submissions": c["submissions"],
                    "pages": c["pages"],
                    "avg_topics": avg_t,
                }
            )
    with (ELEMZES_DIR / "stat_3b_honap_ev_hoterkep.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_3b[0].keys()))
        w.writeheader()
        w.writerows(rows_3b)

    # Rövid összegző diagnosztika
    dur_valid = [r for r in attendance_rows if r["has_duration"]]
    print(f"[✓] Elemzett napirendi blokkok: {total_blocks}")
    print("\n1A. Szakterületek összesen:")
    dom_tot = Counter()
    for (_, _, d), cnt in domain_q_counts.items():
        dom_tot[d] += cnt
    for d, cnt in dom_tot.most_common():
        print(f"  {d:42s}: {cnt:4d} ({cnt/total_blocks*100:4.1f}%)")

    print("\n1B. Döntéstípusok összesen:")
    dec_tot = Counter()
    for (_, _, dec), cnt in decision_q_counts.items():
        dec_tot[dec] += cnt
    for dec, cnt in dec_tot.most_common():
        print(f"  {dec:44s}: {cnt:4d} ({cnt/total_blocks*100:4.1f}%)")

    print("\n2A. Top 6 tárcaközi együttműködés / egyeztetés pár:")
    for (a, b), cnt in pair_counts.most_common(6):
        print(f"  {a} <-> {b}: {cnt} közös/egyeztetett ügy")

    print(
        f"\n2B. Időtartam adatok: {len(dur_valid)}/{len(attendance_rows)} ülésnél van óra-perc lábjegyzet "
        f"(átlag: {sum(float(r['duration_hours']) for r in dur_valid)/len(dur_valid):.2f} óra, "
        f"max: {max(float(r['duration_hours']) for r in dur_valid):.2f} óra)"
    )

    print("\n3A. Kiemelt reformügyek érintett napirendi pontjai / említései:")
    ft_items = Counter()
    ft_ment = Counter()
    for r in flagship_rows:
        ft_items[r["topic"]] += r["agenda_items_hitting"]
        ft_ment[r["topic"]] += r["mentions"]
    for t, _ in FLAGSHIP_TOPICS:
        print(f"  {t:48s}: {ft_items[t]:3d} napirendi pont ({ft_ment[t]:4d} szöveges említés)")


if __name__ == "__main__":
    main()
