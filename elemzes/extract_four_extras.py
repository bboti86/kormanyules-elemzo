#!/usr/bin/env python3
"""
Negyedik elemzési csomag (14–17. ábra adatbázisa): Kulisszák mögötti kormányzási mechanizmusok (2010–2012).

1. 5A – Határidő-szigor ('Határidő: azonnal' vs. dátumos / folyamatos / következő üléses feladatok):
   - stat_5a_hataridok_kategoria.csv     – Éves és összesített határidő-típus megoszlás
   - stat_5a_hataridok_felelos.csv       – Tárcánkénti felelősségi terhelés, 'azonnal' arány és medián átfutási idő
   - stat_5a_hataridok_egyedi_napok.csv  – Konkrét naptári dátummal ellátott feladatok átfutási ideje (napokban)

2. 5B – Zárt ('2000-es' / '3000-es') kormányhatározatok és minősített ügyek vs. nyilvános jogforrások:
   - stat_5b_jogszabaly_es_nyilvanossag.csv – Mind a 2 508 napirendi blokk jogforrási és nyilvánossági besorolása
   - stat_5b_zart_hatarozatok_tarca.csv     – Zárt és minősített ügyek megoszlása tárcánként és altípusonként
   - stat_5b_zart_hatarozatok_lista.csv     – Konkrét zárt (2000/3000-es) és minősített/nemzetbiztonsági ügyek katalógusa

3. 5C – 'Napirend előtt' szóbeli miniszteri tájékoztatók világa:
   - stat_5c_napirend_elott_idovonal.csv    – Mind a 126 ülés napirend előtti aktivitása (szóbeli blokkok száma, hossza)
   - stat_5c_napirend_elott_szereplok.csv   – Felszólalók és témakörök megoszlása napirend előtt
   - stat_5c_napirend_elott_esemenyek.csv   – Konkrét napirend előtti szóbeli tájékoztatók katalógusa

4. 5D – Költségvetési forintösszegek szövegbányászata ('millió Ft', 'milliárd Ft'):
   - stat_5d_penzosszegek_egyedi.csv        – Pénzösszeget tartalmazó napirendi pontok (vezető összeg, tárca, szakterület)
   - stat_5d_penzosszegek_tarca.csv         – Tárcánkénti pénzügyi eloszlás (medián, operatív vs. makrotételek)
   - stat_5d_penzosszegek_szakterulet.csv   – Szakterületi és éves pénzügyi aggregáció

Valamint:
   - docs/data/extras_summary.json          – Weboldal és MCP szerver számára strukturált összefoglaló JSON
"""

from __future__ import annotations

import csv
import datetime
import gzip
import json
import re
import statistics
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from elemzes.build_web_data import clean_item_title
from elemzes.extract_deep_analytics import (
    ITEM_START_RE,
    MINISTRY_SHORT,
    ROLE_TO_MINISTRY,
    classify_decision,
    classify_domain,
    extract_block_roles,
    split_into_agenda_blocks,
)
from elemzes.extract_presenters import classify_clause_to_role

REPO_DIR = Path(__file__).resolve().parent.parent
ELEMZES_DIR = REPO_DIR / "elemzes"
DATA_DIR = REPO_DIR / "data"
DOCS_DATA_DIR = REPO_DIR / "docs" / "data"
FULL_OCR_GZ = DATA_DIR / "kormanyulesek_2010_2012_full_ocr.json.gz"

HU_MONTHS = {
    "januar": 1,
    "februar": 2,
    "marcius": 3,
    "aprilis": 4,
    "majus": 5,
    "junius": 6,
    "julius": 7,
    "augusztus": 8,
    "szeptember": 9,
    "oktober": 10,
    "november": 11,
    "december": 12,
}

WORD_NUMBERS_M_HUF = [
    (r"\begymilliard\s+forint", 1000.0),
    (r"\bketmilliard\s+forint", 2000.0),
    (r"\bharommilliard\s+forint", 3000.0),
    (r"\botmilliard\s+forint", 5000.0),
    (r"\btizmilliard\s+forint", 10000.0),
    (r"\bszazmillio\s+forint", 100.0),
    (r"\bketszazmillio\s+forint", 200.0),
    (r"\bharomszazmillio\s+forint", 300.0),
    (r"\botszazmillio\s+forint", 500.0),
    (r"\botvenmillio\s+forint", 50.0),
    (r"\bhuszmillio\s+forint", 20.0),
    (r"\btizmillio\s+forint", 10.0),
]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return s.lower()


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def extract_ministries_from_felelos_text(felelos_text: str) -> list[str]:
    """Kinyeri a felelős tárcák rövidítését a 'Felelős:' sor szövegéből."""
    nt = norm(felelos_text)
    if "valamennyi miniszter" in nt or "osszes miniszter" in nt:
        return ["Valamennyi miniszter"]

    cut = re.split(r"\b(?:a kormany|feladat|hatarido|egyetertesben\s+a)\b", nt)[0]
    parts = re.split(r"[,;/]|\bes\b", cut)
    mins: list[str] = []
    for part in parts:
        p = part.strip()
        if not p:
            continue
        roles_res = classify_clause_to_role(p)
        if roles_res:
            rlist = roles_res if isinstance(roles_res, list) else [roles_res]
            matched_any = False
            for r_item in rlist:
                mshort = MINISTRY_SHORT.get(ROLE_TO_MINISTRY.get(r_item, ""), "")
                if mshort and mshort not in mins:
                    mins.append(mshort)
                    matched_any = True
            if matched_any:
                continue
        fallback_map = [
            (r"igazsagugy|kozigazgatas", "KIM"),
            (r"nemzetgazdasag", "NGM"),
            (r"nemzeti\s+fejleszt", "NFM"),
            (r"belugy", "BM"),
            (r"eroforras|emberi\s+eroforr", "NEFMI/EMMI"),
            (r"videkfejleszt", "VM"),
            (r"kulugy", "KÜM"),
            (r"honvedel", "HM"),
            (r"miniszterelnok|tarca\s+nelkul|allamtitkar", "ME / TNM"),
        ]
        for pat, code in fallback_map:
            if re.search(pat, p) and code not in mins:
                mins.append(code)
    return mins


def infer_ministries_anywhere(text: str) -> list[str]:
    """Általános tárcafelismerés olyan blokkokhoz is, ahol az 'Előterjesztő:' sor OCR-sérült."""
    roles = extract_block_roles(text)
    mins: list[str] = []
    for r in roles:
        ms = MINISTRY_SHORT.get(ROLE_TO_MINISTRY.get(r, ""), "")
        if ms and ms not in mins:
            mins.append(ms)
    if mins:
        return mins
    nt = norm(text)
    fallback_map = [
        (r"igazsagugy|kozigazgatas|\bkim\b", "KIM"),
        (r"nemzetgazdasag|\bngm\b", "NGM"),
        (r"nemzeti\s+fejleszt|\bnfm\b|vagyon", "NFM"),
        (r"belugy|\bbm\b|rendvedel|terrorelharit|nemzetbiztonsagi\s+kabinet", "BM"),
        (r"eroforras|emberi\s+eroforr|exoforras", "NEFMI/EMMI"),
        (r"videkfejleszt|\bvm\b", "VM"),
        (r"kulugy|\bkum\b", "KÜM"),
        (r"honvedel|\bhm\b|katonai\s+szerepvallalas|\bisaf\b", "HM"),
    ]
    for pat, code in fallback_map:
        if re.search(pat, nt) and code not in mins:
            mins.append(code)
    return mins if mins else ["ME / TNM"]


def parse_deadline_tail(tail_raw: str, meeting_date: datetime.date) -> tuple[str, int | None, str]:
    """
    Besorolja a 'Határidő:' utáni szövegrészt (levágva a kétoszlopos OCR jobb hasábját).
    Visszatér: (category, delta_days_or_None, clean_snippet)
    """
    snippet = tail_raw.strip()[:75]
    snippet = re.split(
        r"\s+(?:A\s+Korm[áa]ny|Az\s+el[őo]terjeszt|Feladat|Felel[őo]s|\d+\.\s+[A-ZÁÉÍÓÖŐÚÜŰ])",
        snippet,
    )[0].strip()
    ns = norm(snippet)

    if re.search(r"^(?:ertelemszeruen\s+)?azonnal\b|\bazonnal\b", ns[:32]):
        return ("Azonnal", 0, "azonnal")

    if re.search(r"kovetkezo\s+(?:kormany)?ules|soron\s+kovetkezo\s+(?:kormany)?ules", ns[:50]):
        return ("Következő ülésre / 1–7 nap", 7, "a Kormány következő ülésére")

    m_date = re.search(
        r"\b(201[0-6])\.?\s*(januar|februar|marcius|aprilis|majus|junius|julius|augusztus|szeptember|oktober|november|december)\s*(\d{1,2})\b",
        ns[:55],
    )
    if m_date:
        yr = int(m_date.group(1))
        mo = HU_MONTHS[m_date.group(2)]
        dy = int(m_date.group(3))
        try:
            dt = datetime.date(yr, mo, dy)
            delta = (dt - meeting_date).days
            if -5 <= delta <= 1460:
                eff_days = max(0, delta)
                clean_dt = f"{yr}. {m_date.group(2)} {dy}."
                if eff_days == 0:
                    return ("Azonnal", 0, clean_dt)
                if eff_days <= 7:
                    return ("Következő ülésre / 1–7 nap", eff_days, clean_dt)
                if eff_days <= 30:
                    return ("Rövid távú (8–30 nap)", eff_days, clean_dt)
                if eff_days <= 90:
                    return ("Középtávú (31–90 nap)", eff_days, clean_dt)
                return ("Hosszú távú (91+ nap)", eff_days, clean_dt)
        except ValueError:
            pass

    m_ym = re.search(
        r"\b(201[0-6])\.?\s*(januar|februar|marcius|aprilis|majus|junius|julius|augusztus|szeptember|oktober|november|december)\b",
        ns[:48],
    )
    if m_ym:
        yr = int(m_ym.group(1))
        mo = HU_MONTHS[m_ym.group(2)]
        day_est = 28 if "vege" in ns[:55] else (1 if "eleje" in ns[:55] else 15)
        try:
            dt = datetime.date(yr, mo, day_est)
            delta = (dt - meeting_date).days
            if -5 <= delta <= 1460:
                eff_days = max(1, delta)
                clean_dt = f"{yr}. {m_ym.group(2)}"
                if eff_days <= 7:
                    return ("Következő ülésre / 1–7 nap", eff_days, clean_dt)
                if eff_days <= 30:
                    return ("Rövid távú (8–30 nap)", eff_days, clean_dt)
                if eff_days <= 90:
                    return ("Középtávú (31–90 nap)", eff_days, clean_dt)
                return ("Hosszú távú (91+ nap)", eff_days, clean_dt)
        except ValueError:
            pass

    m_md = re.search(
        r"^(januar|februar|marcius|aprilis|majus|junius|julius|augusztus|szeptember|oktober|november|december)\s+(\d{1,2})\b",
        ns[:35],
    )
    if m_md:
        mo = HU_MONTHS[m_md.group(1)]
        dy = int(m_md.group(2))
        yr = meeting_date.year + (1 if mo < meeting_date.month - 1 else 0)
        try:
            dt = datetime.date(yr, mo, dy)
            delta = (dt - meeting_date).days
            if 0 <= delta <= 370:
                clean_dt = f"{yr}. {m_md.group(1)} {dy}."
                if delta == 0:
                    return ("Azonnal", 0, clean_dt)
                if delta <= 7:
                    return ("Következő ülésre / 1–7 nap", delta, clean_dt)
                if delta <= 30:
                    return ("Rövid távú (8–30 nap)", delta, clean_dt)
                if delta <= 90:
                    return ("Középtávú (31–90 nap)", delta, clean_dt)
                return ("Hosszú távú (91+ nap)", delta, clean_dt)
        except ValueError:
            pass

    if re.search(r"\bfolyamatos\b", ns[:40]):
        return ("Folyamatos", None, "folyamatos")

    return ("Eseményhez / eljáráshoz kötött", None, snippet[:50])


def detect_closed_or_classified(block_raw: str) -> tuple[bool, str, list[str]]:
    """
    Megvizsgálja, hogy a szövegegység zárt ('2000-es' vagy '3000-es') kormányhatározatot
    vagy minősített / nemzetbiztonsági ügyet érint-e.
    Szigorúan kizárja a 'Natura 2000' és a '2010/2011' típusú tanév/irányelv számokat!
    """
    nb = norm(block_raw)
    nb_clean = re.sub(r"natur[az]\s*2000(?:[-\s]*es)?", "natura_terulet", nb)

    codes_3000 = sorted(set(re.findall(r"\b(30\d{2}/(?:199\d|20[01]\d))\b", nb_clean)))
    has_3000_phrase = bool(
        re.search(
            r"\b3000[-\s]*es\b.{0,95}(?:kormanyhatarozat|korm\.\s*hat|hatarozat)",
            nb_clean,
            flags=re.DOTALL,
        )
    )

    codes_2000_set: set[str] = set()
    for m in re.finditer(r"\b(20\d{2}|2[1-9]\d{2})/(199\d|20[01]\d)\b(?!\s*/\s*(?:ek|eu|egk))", nb_clean):
        c1, c2 = int(m.group(1)), int(m.group(2))
        if c2 == c1 + 1 and 2000 <= c1 <= 2016:
            continue
        after = nb_clean[m.end() : m.end() + 55]
        before = nb_clean[max(0, m.start() - 45) : m.start()]
        if re.search(r"korm|kofat|hatarozat|hat\.|modositas|szolo|pontja|végrehajt|vegrehajt", before + " " + after):
            codes_2000_set.add(f"{m.group(1)}/{m.group(2)}")
    codes_2000 = sorted(codes_2000_set)

    has_2000_phrase = bool(
        re.search(
            r"\b2000[-\s]*es\b.{0,95}(?:kormanyhatarozat|korm\.\s*hat|hatarozat)|\bnem\s+nyilvanos\s+kormanyhatarozat",
            nb_clean,
            flags=re.DOTALL,
        )
    )

    has_classified = bool(
        re.search(
            r"\(\s*minositet+\s*\)|minositet+\s+el[o0][tz]e[lr]jesztes|minositet+\s+adat|"
            r"nemzetbiztonsagi\s+(?:kabinet|szolgalat|koordinacio|szervezet|kozbeszerzes|felsooktatas)|"
            r"informacios\s+hivatal|alkotmanyvedelmi\s+hivatal|"
            r"terrorelharitasi\s+kozpont|katonai\s+nemzetbiztonsagi|titkos\s+informaciogyujt",
            nb_clean,
        )
    )

    all_codes = sorted(set(codes_3000 + codes_2000))
    if codes_3000 or has_3000_phrase:
        if has_3000_phrase and not codes_3000:
            all_codes.append("3000-es Korm. hat. (E.ON)")
        return (True, "3000-es zárt Korm. határozat", all_codes)
    if codes_2000 or has_2000_phrase:
        if has_2000_phrase and not codes_2000:
            all_codes.append("2000-es Korm. hat.")
        return (True, "2000-es nem nyilvános Korm. határozat", all_codes)
    if has_classified:
        return (True, "Minősített / nemzetbiztonsági napirend", all_codes)
    return (False, "", [])


def split_all_raw_sections(meeting: dict) -> list[str]:
    """
    Nyers szakaszokra bontja az ülést (beleértve a 'Napirend előtt' blokkot és az olyan
    vízjelezett napirendi pontokat is, ahol az 'Előterjesztő:' szó OCR-hibás lett),
    hogy egyetlen 2000/3000-es vagy minősített ügy se vesszen el.
    """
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
            if cur and len(" ".join(cur)) > 90:
                blocks.append(cur)
                cur = [ln]
            else:
                cur.append(ln)
        else:
            cur.append(ln)
    if cur:
        blocks.append(cur)
    return ["\n".join(b) for b in blocks if len(" ".join(b)) >= 40]


def classify_legal_instrument(block_raw: str, is_closed: bool) -> str:
    """Besorolja a napirendi pontot jogforrási és nyilvánossági szint szerint (5 kategória)."""
    if is_closed:
        return "Zárt (2000/3000-es) határozat vagy minősített ügy"
    title_part = norm(clean_item_title(block_raw))
    nb = norm(block_raw)

    # 1. Törvényjavaslat / Alaptörvény / OGY-határozat (Parlament elé kerülő jogalkotás)
    if re.search(
        r"torvenyjavaslat|alaptorveny|orszaggyulesi\s+hatarozat|torveny\s+modositasarol|"
        r"torvenyek\s+modositasarol|torveny\s+koncepcio|torvenyrol|alkotmany",
        title_part + " " + nb[:260],
    ):
        return "Törvényjavaslat / OGY-előterjesztés (Parlament)"

    # 2. Kormányrendelet (Magyar Közlönyben kihirdetett jogszabály)
    if re.search(r"kormanyrendelet|korm\.\s*rendelet|\brendelet\s+modositas|\brendeletrol", title_part + " " + nb[:300]):
        return "Kormányrendelet (Magyar Közlöny)"

    # 3. Nyilvános (1000-es) kormányhatározat / normatív végrehajtási határozat (Feladat–Felelős–Határidővel)
    if re.search(
        r"kormanyhatarozat|korm\.\s*hatarozat|\b1\d{3}/20[01]\d\b|hatarozat[-\s]*tervezet|"
        r"\bfeladat\s*:|\bhat[a]?r[i1l]d[o0]\s*:",
        nb,
    ):
        return "Nyilvános Korm. határozat / utasítás (1000-es / feladat)"

    # 4. Belső jegyzőkönyvi döntés, jelentés, tájékoztató vagy tárgyalási mandátum
    return "Belső jegyzőkönyvi állásfoglalás / jelentés / mandátum"


PREAGENDA_SPEAKERS = [
    ("Orbán Viktor (miniszterelnök)", r"\bminiszterelnok\b(?!\s*[-\s]*helyettes)"),
    ("Matolcsy György (NGM)", r"nemzetgazdasagi\s+miniszter|matolcsy"),
    ("Martonyi János (KÜM)", r"kulugyminiszter|martonyi"),
    ("Navracsics Tibor (KIM)", r"kozigazgatasi\s+es\s+igazsagugyi\s+miniszter|navracsics"),
    ("Pintér Sándor (BM)", r"belugyminiszter|pinter"),
    ("Fellegi Tamás / Németh Lászlóné (NFM)", r"nemzeti\s+fejlesztesi\s+miniszter|fellegi|nemeth\s+laszlone"),
    ("Réthelyi Miklós / Balog Zoltán (NEFMI/EMMI)", r"(?:nemzeti|emberi)\s+eroforras\w*\s+miniszter|rethelyi|balog\s+zoltan"),
    ("Fazekas Sándor (VM)", r"videkfejlesztesi\s+miniszter|fazekas"),
    ("Hende Csaba (HM)", r"honvedelmi\s+miniszter|hende"),
    ("Semjén Zsolt (miniszterelnök-h.)", r"miniszterelnok[-\s]*helyettes|semjen"),
    ("Közjogi / külső meghívott (KE, MNB, ÁSZ)", r"koztarsasagi\s+elnok|schmitt|jegybank|simor|allami\s+szamvevoszek|domokos"),
]

PREAGENDA_THEMES = [
    (
        "Makrogazdaság, IMF, árfolyam és bankok",
        r"\bimf\b|valutaalap|arfolyam|frank|forint|deviza|bank|koltsegvetes|szell\s+kalman|ado|hitelminosit|kamat|inflacio|gazdasag",
    ),
    (
        "EU-elnökség, külpolitika és nemzetközi sajtó",
        r"\beu\b|unio|elnokseg|brusszel|bizottsag|kulpolitika|moszkva|kina|orosz|nemet|sajto|kulfoldi|nagykovet|horvat|romania|szlovak",
    ),
    (
        "Alkotmányozás, politikai stratégia és konzultáció",
        r"alaptorveny|alkotmany|konzultacio|orszaggyules|parlament|frakcio|valasztas|kommunikacio|kormanyzati\s+munka|muvesz\s+utca|strategia",
    ),
    (
        "Belbiztonság, katasztrófavédelem és rendvédelem",
        r"arviz|belviz|vorosiszap|katasztrofa|rendor|rendvedel|nyugdij|tuntetes|rendkivuli\s+hideg|idojaras|jarvany",
    ),
]


def extract_preagenda_from_meeting(meeting: dict) -> str:
    """Kinyeri a 'Napirend előtt' szakaszt az ülés első érdemi oldalairól."""
    body_pages = [p["text"] for p in meeting["pages"] if not p.get("is_cover")]
    if not body_pages:
        return ""
    head_text = "\n".join(body_pages[:2])
    lines = head_text.splitlines()

    capture = False
    collected: list[str] = []
    for ln in lines:
        nln = norm(ln).strip()
        if not capture:
            if re.search(r"\bnapirend\s+el[oöő0]tt\b", nln):
                capture = True
                after = re.split(r"napirend\s+el[oöőó0]tt\s*:?", ln, flags=re.I)
                if len(after) > 1 and after[1].strip():
                    collected.append(after[1].strip())
                continue
        else:
            if re.match(r"^(?:1\.|1\)|i\.)\s+[a-z]", nln):
                break
            if re.match(r"^eloterjeszto\s*:", nln):
                if collected:
                    collected.pop()
                break
            if ln.strip():
                collected.append(ln.strip())

    return " ".join(collected).strip()


def strip_preagenda_prefix_from_first_block(block_raw: str) -> str:
    """Ha az 1. napirendi blokk elején rajta maradt a 'Napirend előtt' szöveg, levágja az '1.' pontig."""
    lines = block_raw.splitlines()
    if not lines:
        return block_raw
    if not re.search(r"\bnapirend\s+el[oöő0]tt\b", norm(" ".join(lines[:3]))):
        return block_raw
    for i, ln in enumerate(lines):
        if i > 0 and re.match(r"^(?:1\.|1\)|I\.)\s+", ln.strip()):
            return "\n".join(lines[i:])
    return block_raw


def extract_huf_amounts_from_block(block_raw: str) -> list[tuple[float, str]]:
    """
    Kinyeri az egyedi forintösszegeket (millió Ft-ra átszámítva) egy szövegblokkból.
    Kezeli az OCR-változatokat ('ihiljárd', 'forig', 'mrd-os', oldalszám-beékelődés,
    tól-ig tartományok középértéke és betűvel kiírt kerek összegek), miközben kizárja
    a devizaösszegeket (EUR, USD, CHF) és a létszámadatokat ('3 millió biztosított').
    """
    text = re.sub(r"\s+", " ", block_raw)
    nt = norm(text)

    found: list[tuple[float, str]] = []
    seen_vals: set[float] = set()

    pat = re.compile(
        r"(?<![\d/.,])"
        r"([1-9]\d{0,3}(?:\s\d{3})*(?:[.,]\d{1,3})?|0[.,]\d{1,3})"
        r"(?:\s*[-–]\s*([1-9]\d{0,3}(?:[.,]\d{1,3})?))?"
        r"\s*(milliard|[i1]h[i1]ljard|mrd\.?|m[i1l]{2,3}[i1l]?o)"
        r"(?:\s*(?:[-–—]+\s*)?(?:\d\s+)?(forint\w*|forig\b|ft\b|-os\b|eur\w*|dollar\w*|usd\b|chf\b|frank\w*))?",
        re.I,
    )

    for m in pat.finditer(nt):
        n1_str = m.group(1).replace(" ", "").replace(",", ".")
        n2_str = (m.group(2) or "").replace(" ", "").replace(",", ".")
        unit_raw = m.group(3).rstrip(".")
        curr = (m.group(4) or "").strip()

        is_bn = bool(re.match(r"^(milliard|[i1]h[i1]ljard|mrd)$", unit_raw))

        # Deviza kizárása
        if curr and re.match(r"^(eur|dollar|usd|chf|frank)", curr):
            continue
        after_tok = nt[m.end() : m.end() + 20].strip()
        if re.match(r"^(eur|dollar|usd|chf|frank|fo\b|ember|lakos|biztositott|m3|kwh|hektar)", after_tok):
            continue

        # 'millio' esetén kötelező a forint/ft utótag
        if not is_bn and not (curr.startswith("forint") or curr == "forig" or curr == "ft"):
            continue
        # 'milliard' / 'mrd' esetén vagy curr forint/ft/-os, vagy egyértelmű költségvetési szövegkörnyezet
        if is_bn and not curr and not re.search(
            r"forint|ft\b|keret|osszeg|hiany|deficit|tartalek|tamogatas|forras|megtakaritas|bevetel|kiadas|vagyon",
            after_tok + " " + nt[max(0, m.start() - 25) : m.start()],
        ):
            continue

        try:
            v1 = float(n1_str)
            val = (v1 + float(n2_str)) / 2.0 if n2_str else v1
        except ValueError:
            continue

        if v1 in (2009.0, 2010.0, 2011.0, 2012.0, 2013.0, 2014.0):
            before_ctx = nt[max(0, m.start() - 20) : m.start()]
            if "evi" in before_ctx or "evben" in before_ctx or "." in text[m.start() : m.start() + 6]:
                continue

        mult = 1000.0 if is_bn else 1.0
        val_m_huf = round(val * mult, 3)

        if val_m_huf < 0.5 or val_m_huf > 4_000_000:
            continue

        dedup_key = round(val_m_huf, 1)
        if dedup_key in seen_vals:
            continue
        seen_vals.add(dedup_key)

        snippet_raw = text[max(0, m.start() - 25) : min(len(text), m.end() + 35)].strip()
        found.append((val_m_huf, snippet_raw))

    # Betűvel kiírt kerek forintösszegek (pl. 'ötvenmillió forintos támogatás')
    for wpat, wval_m in WORD_NUMBERS_M_HUF:
        for wm in re.finditer(wpat, nt):
            if round(wval_m, 1) not in seen_vals:
                seen_vals.add(round(wval_m, 1))
                snippet_raw = text[max(0, wm.start() - 20) : min(len(text), wm.end() + 30)].strip()
                found.append((wval_m, snippet_raw))

    return found


def main() -> None:
    with gzip.open(FULL_OCR_GZ, "rt", encoding="utf-8") as f:
        meetings = json.load(f)

    deadline_cat_by_year: dict[int, Counter] = defaultdict(Counter)
    ministry_deadlines: dict[str, list[dict]] = defaultdict(list)
    dated_tasks_rows: list[dict] = []
    total_deadline_mentions = 0

    legal_by_year: dict[int, Counter] = defaultdict(Counter)
    closed_by_ministry_subcat: Counter = Counter()
    closed_items_list: list[dict] = []

    preagenda_timeline_rows: list[dict] = []
    preagenda_events_rows: list[dict] = []
    preagenda_speaker_theme: Counter = Counter()
    preagenda_speaker_totals: Counter = Counter()
    preagenda_theme_totals: Counter = Counter()

    budget_item_rows: list[dict] = []

    for m_idx, m in enumerate(meetings, start=1):
        yr = int(m["year"])
        m_date = datetime.date.fromisoformat(m["start_date"])
        quarter = f"{yr}-Q{(m_date.month - 1) // 3 + 1}"
        dl = m["date_label"]

        # --- 5C: Napirend előtt ---
        pre_txt = extract_preagenda_from_meeting(m)
        has_pre = bool(pre_txt and len(pre_txt) >= 25)
        pre_speakers_this_meeting: list[str] = []
        pre_themes_this_meeting: list[str] = []

        if has_pre:
            chunks = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÖŐÚÜŰ])", pre_txt)
            segments: list[str] = []
            cur_seg = ""
            for ch in chunks:
                nch = norm(ch)
                starts_new_actor = any(re.search(pat, nch[:95]) for _, pat in PREAGENDA_SPEAKERS)
                if starts_new_actor and cur_seg:
                    segments.append(cur_seg.strip())
                    cur_seg = ch
                else:
                    cur_seg = (cur_seg + " " + ch).strip()
            if cur_seg:
                segments.append(cur_seg.strip())

            for seg in segments:
                nseg = norm(seg)
                matched_spk = [label for label, pat in PREAGENDA_SPEAKERS if re.search(pat, nseg)]
                if not matched_spk:
                    matched_spk = ["Általános kormányzati tájékoztató"]

                matched_thm = "Kormányzati munkarend és intézményi ügyek"
                for tlabel, tpat in PREAGENDA_THEMES:
                    if re.search(tpat, nseg):
                        matched_thm = tlabel
                        break

                primary_spk = matched_spk[0]
                preagenda_speaker_totals[primary_spk] += 1
                preagenda_theme_totals[matched_thm] += 1
                preagenda_speaker_theme[(primary_spk, matched_thm)] += 1

                if primary_spk not in pre_speakers_this_meeting:
                    pre_speakers_this_meeting.append(primary_spk)
                if matched_thm not in pre_themes_this_meeting:
                    pre_themes_this_meeting.append(matched_thm)

                preagenda_events_rows.append(
                    {
                        "meeting_index": m_idx,
                        "year": yr,
                        "date": m["start_date"],
                        "date_label": dl,
                        "speaker": primary_spk,
                        "all_speakers": "; ".join(matched_spk),
                        "theme": matched_thm,
                        "char_length": len(seg),
                        "summary_excerpt": re.sub(r"\s+", " ", seg)[:280],
                    }
                )

        preagenda_timeline_rows.append(
            {
                "meeting_index": m_idx,
                "year": yr,
                "quarter": quarter,
                "date": m["start_date"],
                "date_label": dl,
                "has_preagenda": 1 if has_pre else 0,
                "interventions_count": len(pre_speakers_this_meeting) if has_pre else 0,
                "char_length": len(pre_txt) if has_pre else 0,
                "speakers": "; ".join(pre_speakers_this_meeting),
                "themes": "; ".join(pre_themes_this_meeting),
                "excerpt": re.sub(r"\s+", " ", pre_txt)[:300] if has_pre else "",
            }
        )

        # --- 5B Kiegészítő teljes szakasz-szkennelés a zárt 2000/3000-es és minősített ügyekre ---
        # (hogy a vízjelezett 'Előterjeszuzfííbs' / 'előzeljesztés' és 'Napirend előtt' zárt határozatok is bekerüljenek)
        raw_sections = split_all_raw_sections(m)
        seen_closed_sigs: set[str] = set()
        for s_idx, rsec in enumerate(raw_sections, start=1):
            is_cl, cl_subcat, cl_codes = detect_closed_or_classified(rsec)
            if not is_cl:
                continue
            sec_title = clean_item_title(rsec)
            ctx_for_min = rsec
            if "napirend elott" in norm(sec_title) and cl_codes:
                pos = norm(rsec).find(norm(cl_codes[0][:9]))
                if pos != -1:
                    ctx_for_min = rsec[max(0, pos - 220) : min(len(rsec), pos + 220)]
                    snip = re.sub(r"\s+", " ", rsec[max(0, pos - 95) : min(len(rsec), pos + 95)]).strip()
                    sec_title = f"Napirend előtt ({cl_codes[0]}): {snip[:140]}"
            sig = f"{m_idx}:{cl_subcat}:{','.join(cl_codes)}:{sec_title[:45]}"
            if sig in seen_closed_sigs:
                continue
            seen_closed_sigs.add(sig)
            t_mins = infer_ministries_anywhere(ctx_for_min)
            for tm in t_mins:
                closed_by_ministry_subcat[(tm, cl_subcat)] += 1
            closed_items_list.append(
                {
                    "meeting_index": m_idx,
                    "year": yr,
                    "quarter": quarter,
                    "date": m["start_date"],
                    "date_label": dl,
                    "seq_in_meeting": s_idx,
                    "subcategory": cl_subcat,
                    "resolution_codes": ", ".join(cl_codes) if cl_codes else "minősített / NB",
                    "ministries": ", ".join(t_mins),
                    "primary_ministry": t_mins[0],
                    "decision": classify_decision(rsec),
                    "title": sec_title,
                }
            )

        # --- Standard 2 508 napirendi blokk feldolgozása (5A, 5B jogforrási arány, 5D pénzügyek) ---
        blocks = split_into_agenda_blocks(m)
        for b_idx, raw_block in enumerate(blocks, start=1):
            block = strip_preagenda_prefix_from_first_block(raw_block) if b_idx == 1 else raw_block
            roles = extract_block_roles(block)
            block_mins: list[str] = []
            for r in roles:
                ms = MINISTRY_SHORT.get(ROLE_TO_MINISTRY.get(r, ""), "")
                if ms and ms not in block_mins:
                    block_mins.append(ms)
            if not block_mins:
                block_mins = infer_ministries_anywhere(block)
            primary_min = block_mins[0]
            dom = classify_domain(block, roles)
            dec = classify_decision(block)
            item_title = clean_item_title(block)

            # 5B: Jogforrási megoszlás a 2 508 napirendi blokkon
            is_cl_blk, _, _ = detect_closed_or_classified(block)
            legal_cat = classify_legal_instrument(block, is_cl_blk)
            legal_by_year[yr][legal_cat] += 1

            # 5A: Határidő: sorok és Felelős: összekapcsolása
            lines = block.splitlines()
            for li, ln in enumerate(lines):
                nln = norm(ln)
                m_hat = re.search(r"\bhat[a]?r[i1l]d[o0]\s*:\s*(.+)", nln)
                if not m_hat:
                    continue
                m_raw = re.search(r"[Hh]at[áa]r[íi1l]d[őoóö0]\s*:\s*(.+)", ln)
                tail_raw = m_raw.group(1) if m_raw else m_hat.group(1)

                cat, delta_days, clean_dl_str = parse_deadline_tail(tail_raw, m_date)
                total_deadline_mentions += 1
                deadline_cat_by_year[yr][cat] += 1

                felelos_chunks: list[str] = []
                for back in range(max(0, li - 6), li + 1):
                    bln = lines[back]
                    mf = re.search(r"[Ff]elel[őoóö0]s\s*:\s*(.+)", bln)
                    if mf:
                        felelos_chunks = [mf.group(1)]
                        for nxt in range(back + 1, li):
                            if not re.search(r"[Hh]at[áa]r|[Ff]eladat", lines[nxt]):
                                felelos_chunks.append(lines[nxt])
                felelos_mins = (
                    extract_ministries_from_felelos_text(" ".join(felelos_chunks))
                    if felelos_chunks
                    else []
                )
                if not felelos_mins:
                    felelos_mins = block_mins

                for fm in felelos_mins:
                    ministry_deadlines[fm].append(
                        {
                            "year": yr,
                            "date": m["start_date"],
                            "category": cat,
                            "delta_days": delta_days,
                            "clean_deadline": clean_dl_str,
                            "title": item_title,
                        }
                    )
                    if delta_days is not None and fm != "Valamennyi miniszter":
                        dated_tasks_rows.append(
                            {
                                "meeting_index": m_idx,
                                "year": yr,
                                "date": m["start_date"],
                                "ministry": fm,
                                "category": cat,
                                "delta_days": delta_days,
                                "deadline_text": clean_dl_str,
                                "title": item_title[:160],
                            }
                        )

            # 5D: Forintösszegek szövegbányászata
            huf_mentions = extract_huf_amounts_from_block(block)
            if huf_mentions:
                vals_m = [v for v, _ in huf_mentions]
                headline_m = max(vals_m)
                sum_distinct_m = round(sum(vals_m), 2)
                best_snip = next(sn for v, sn in huf_mentions if v == headline_m)
                is_macro = headline_m > 100_000.0
                budget_item_rows.append(
                    {
                        "meeting_index": m_idx,
                        "year": yr,
                        "quarter": quarter,
                        "date": m["start_date"],
                        "date_label": dl,
                        "seq_in_meeting": b_idx,
                        "primary_ministry": primary_min,
                        "ministries": ", ".join(block_mins),
                        "domain": dom,
                        "decision": dec,
                        "headline_m_huf": round(headline_m, 2),
                        "headline_bn_huf": round(headline_m / 1000.0, 4),
                        "distinct_mentions_count": len(vals_m),
                        "sum_distinct_m_huf": sum_distinct_m,
                        "scale_tier": "Makroköltségvetési tétel (>100 Mrd Ft)"
                        if is_macro
                        else "Operatív / ágazati tétel (≤100 Mrd Ft)",
                        "title": item_title,
                        "amount_context": best_snip,
                    }
                )

    # ==========================================================================
    # CSV EXPORT 5A: HATÁRIDŐK
    # ==========================================================================
    cat_order = [
        "Azonnal",
        "Következő ülésre / 1–7 nap",
        "Rövid távú (8–30 nap)",
        "Középtávú (31–90 nap)",
        "Hosszú távú (91+ nap)",
        "Folyamatos",
        "Eseményhez / eljáráshoz kötött",
    ]
    rows_5a_cat: list[dict] = []
    for yr in (2010, 2011, 2012):
        ytot = sum(deadline_cat_by_year[yr].values()) or 1
        for c in cat_order:
            cnt = deadline_cat_by_year[yr][c]
            rows_5a_cat.append(
                {
                    "year": str(yr),
                    "category": c,
                    "count": cnt,
                    "share_pct": round(cnt / ytot * 100, 2),
                }
            )
    all_cat_tot = sum(sum(deadline_cat_by_year[y].values()) for y in (2010, 2011, 2012)) or 1
    for c in cat_order:
        cnt = sum(deadline_cat_by_year[y][c] for y in (2010, 2011, 2012))
        rows_5a_cat.append(
            {
                "year": "Összesen (2010–2012)",
                "category": c,
                "count": cnt,
                "share_pct": round(cnt / all_cat_tot * 100, 2),
            }
        )
    write_csv(ELEMZES_DIR / "stat_5a_hataridok_kategoria.csv", ["year", "category", "count", "share_pct"], rows_5a_cat)

    rows_5a_min: list[dict] = []
    for mcode, tasks in sorted(ministry_deadlines.items(), key=lambda kv: len(kv[1]), reverse=True):
        tot = len(tasks)
        c_az = sum(1 for t in tasks if t["category"] == "Azonnal")
        c_7d = sum(1 for t in tasks if t["category"] == "Következő ülésre / 1–7 nap")
        c_30d = sum(1 for t in tasks if t["category"] == "Rövid távú (8–30 nap)")
        c_90p = sum(1 for t in tasks if t["category"] in ("Középtávú (31–90 nap)", "Hosszú távú (91+ nap)"))
        c_foly = sum(1 for t in tasks if t["category"] == "Folyamatos")
        c_esem = sum(1 for t in tasks if t["category"] == "Eseményhez / eljáráshoz kötött")
        days_all = [t["delta_days"] for t in tasks if t["delta_days"] is not None]
        days_pos = [d for d in days_all if d > 0]
        rows_5a_min.append(
            {
                "ministry": mcode,
                "total_tasks": tot,
                "azonnal_count": c_az,
                "azonnal_pct": round(c_az / tot * 100, 1),
                "within_7d_count": c_7d,
                "urgent_le7d_pct": round((c_az + c_7d) / tot * 100, 1),
                "d8_30_count": c_30d,
                "d31_plus_count": c_90p,
                "folyamatos_count": c_foly,
                "event_bound_count": c_esem,
                "dated_tasks_count": len(days_all),
                "median_days_including_zero": round(statistics.median(days_all), 1) if days_all else "",
                "median_calendar_days_gt0": round(statistics.median(days_pos), 1) if days_pos else "",
                "mean_calendar_days_gt0": round(statistics.mean(days_pos), 1) if days_pos else "",
            }
        )
    write_csv(
        ELEMZES_DIR / "stat_5a_hataridok_felelos.csv",
        list(rows_5a_min[0].keys()),
        rows_5a_min,
    )
    write_csv(
        ELEMZES_DIR / "stat_5a_hataridok_egyedi_napok.csv",
        ["meeting_index", "year", "date", "ministry", "category", "delta_days", "deadline_text", "title"],
        dated_tasks_rows,
    )

    # ==========================================================================
    # CSV EXPORT 5B: JOGFORRÁSOK ÉS ZÁRT / MINŐSÍTETT HATÁROZATOK
    # ==========================================================================
    legal_order = [
        "Törvényjavaslat / OGY-előterjesztés (Parlament)",
        "Kormányrendelet (Magyar Közlöny)",
        "Nyilvános Korm. határozat / utasítás (1000-es / feladat)",
        "Belső jegyzőkönyvi állásfoglalás / jelentés / mandátum",
        "Zárt (2000/3000-es) határozat vagy minősített ügy",
    ]
    rows_5b_leg: list[dict] = []
    for yr in (2010, 2011, 2012):
        ytot = sum(legal_by_year[yr].values()) or 1
        for lc in legal_order:
            cnt = legal_by_year[yr][lc]
            rows_5b_leg.append(
                {
                    "year": str(yr),
                    "instrument_tier": lc,
                    "count": cnt,
                    "share_pct": round(cnt / ytot * 100, 2),
                }
            )
    all_leg_tot = sum(sum(legal_by_year[y].values()) for y in (2010, 2011, 2012)) or 1
    for lc in legal_order:
        cnt = sum(legal_by_year[y][lc] for y in (2010, 2011, 2012))
        rows_5b_leg.append(
            {
                "year": "Összesen (2010–2012)",
                "instrument_tier": lc,
                "count": cnt,
                "share_pct": round(cnt / all_leg_tot * 100, 2),
            }
        )
    write_csv(
        ELEMZES_DIR / "stat_5b_jogszabaly_es_nyilvanossag.csv",
        ["year", "instrument_tier", "count", "share_pct"],
        rows_5b_leg,
    )

    rows_5b_min: list[dict] = []
    all_mins_closed = sorted({m for m, _ in closed_by_ministry_subcat})
    for mc in all_mins_closed:
        for subc in (
            "3000-es zárt Korm. határozat",
            "2000-es nem nyilvános Korm. határozat",
            "Minősített / nemzetbiztonsági napirend",
        ):
            cnt = closed_by_ministry_subcat[(mc, subc)]
            if cnt > 0:
                rows_5b_min.append({"ministry": mc, "subcategory": subc, "count": cnt})
    write_csv(
        ELEMZES_DIR / "stat_5b_zart_hatarozatok_tarca.csv",
        ["ministry", "subcategory", "count"],
        rows_5b_min,
    )
    write_csv(
        ELEMZES_DIR / "stat_5b_zart_hatarozatok_lista.csv",
        [
            "meeting_index",
            "year",
            "quarter",
            "date",
            "date_label",
            "seq_in_meeting",
            "subcategory",
            "resolution_codes",
            "ministries",
            "primary_ministry",
            "decision",
            "title",
        ],
        closed_items_list,
    )

    # ==========================================================================
    # CSV EXPORT 5C: 'NAPIREND ELŐTT'
    # ==========================================================================
    write_csv(
        ELEMZES_DIR / "stat_5c_napirend_elott_idovonal.csv",
        [
            "meeting_index",
            "year",
            "quarter",
            "date",
            "date_label",
            "has_preagenda",
            "interventions_count",
            "char_length",
            "speakers",
            "themes",
            "excerpt",
        ],
        preagenda_timeline_rows,
    )
    rows_5c_spk: list[dict] = []
    for (spk, thm), cnt in sorted(preagenda_speaker_theme.items(), key=lambda kv: kv[1], reverse=True):
        rows_5c_spk.append(
            {
                "speaker": spk,
                "theme": thm,
                "count": cnt,
                "speaker_total": preagenda_speaker_totals[spk],
            }
        )
    write_csv(
        ELEMZES_DIR / "stat_5c_napirend_elott_szereplok.csv",
        ["speaker", "theme", "count", "speaker_total"],
        rows_5c_spk,
    )
    write_csv(
        ELEMZES_DIR / "stat_5c_napirend_elott_esemenyek.csv",
        [
            "meeting_index",
            "year",
            "date",
            "date_label",
            "speaker",
            "all_speakers",
            "theme",
            "char_length",
            "summary_excerpt",
        ],
        preagenda_events_rows,
    )

    # ==========================================================================
    # CSV EXPORT 5D: FORINTÖSSZEGEK SZÖVEGBÁNYÁSZATA
    # ==========================================================================
    budget_item_rows_sorted = sorted(budget_item_rows, key=lambda r: r["headline_m_huf"], reverse=True)
    write_csv(
        ELEMZES_DIR / "stat_5d_penzosszegek_egyedi.csv",
        list(budget_item_rows_sorted[0].keys()),
        budget_item_rows_sorted,
    )

    by_min_vals: dict[str, list[dict]] = defaultdict(list)
    for r in budget_item_rows:
        by_min_vals[r["primary_ministry"]].append(r)

    rows_5d_min: list[dict] = []
    for mc, items in sorted(by_min_vals.items(), key=lambda kv: len(kv[1]), reverse=True):
        all_v = [x["headline_m_huf"] for x in items]
        op_v = [x["headline_m_huf"] for x in items if x["headline_m_huf"] <= 100_000.0]
        mac_v = [x["headline_m_huf"] for x in items if x["headline_m_huf"] > 100_000.0]
        rows_5d_min.append(
            {
                "ministry": mc,
                "monetized_items_count": len(items),
                "operational_items_le100bn": len(op_v),
                "macro_items_gt100bn": len(mac_v),
                "median_m_huf": round(statistics.median(all_v), 2),
                "operational_sum_bn_huf": round(sum(op_v) / 1000.0, 2),
                "macro_sum_bn_huf": round(sum(mac_v) / 1000.0, 2),
                "max_single_bn_huf": round(max(all_v) / 1000.0, 2),
            }
        )
    write_csv(
        ELEMZES_DIR / "stat_5d_penzosszegek_tarca.csv",
        list(rows_5d_min[0].keys()),
        rows_5d_min,
    )

    by_dom_yr: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for r in budget_item_rows:
        by_dom_yr[(r["domain"], r["year"])].append(r)
    rows_5d_dom: list[dict] = []
    for (dom, yr), items in sorted(by_dom_yr.items()):
        op_v = [x["headline_m_huf"] for x in items if x["headline_m_huf"] <= 100_000.0]
        all_v = [x["headline_m_huf"] for x in items]
        rows_5d_dom.append(
            {
                "domain": dom,
                "year": yr,
                "items_count": len(items),
                "operational_items_count": len(op_v),
                "operational_sum_bn_huf": round(sum(op_v) / 1000.0, 2),
                "total_headline_bn_huf": round(sum(all_v) / 1000.0, 2),
                "median_m_huf": round(statistics.median(all_v), 2),
            }
        )
    write_csv(
        ELEMZES_DIR / "stat_5d_penzosszegek_szakterulet.csv",
        list(rows_5d_dom[0].keys()),
        rows_5d_dom,
    )

    meetings_with_pre = sum(1 for r in preagenda_timeline_rows if r["has_preagenda"])
    summary_payload = {
        "deadlines": {
            "total_explicit_deadlines": total_deadline_mentions,
            "by_category_total": [r for r in rows_5a_cat if r["year"] == "Összesen (2010–2012)"],
            "by_ministry": rows_5a_min,
        },
        "secrecy_and_instruments": {
            "instrument_tiers_total": [r for r in rows_5b_leg if r["year"] == "Összesen (2010–2012)"],
            "closed_or_classified_count": len(closed_items_list),
            "closed_items": closed_items_list,
        },
        "pre_agenda": {
            "meetings_with_preagenda": meetings_with_pre,
            "meetings_total": len(meetings),
            "share_pct": round(meetings_with_pre / len(meetings) * 100, 1),
            "total_interventions": len(preagenda_events_rows),
            "top_speakers": [
                {"speaker": spk, "count": cnt}
                for spk, cnt in preagenda_speaker_totals.most_common()
            ],
            "themes": [
                {"theme": thm, "count": cnt}
                for thm, cnt in preagenda_theme_totals.most_common()
            ],
        },
        "budget_mentions": {
            "monetized_agenda_items": len(budget_item_rows),
            "operational_items_le100bn": sum(1 for r in budget_item_rows if r["headline_m_huf"] <= 100_000.0),
            "operational_sum_bn_huf": round(
                sum(r["headline_m_huf"] for r in budget_item_rows if r["headline_m_huf"] <= 100_000.0) / 1000.0, 2
            ),
            "macro_items_gt100bn": sum(1 for r in budget_item_rows if r["headline_m_huf"] > 100_000.0),
            "by_ministry": rows_5d_min,
            "top_operational_items": [r for r in budget_item_rows_sorted if r["headline_m_huf"] <= 100_000.0][:15],
            "top_macro_items": [r for r in budget_item_rows_sorted if r["headline_m_huf"] > 100_000.0][:10],
        },
    }
    DOCS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DOCS_DATA_DIR / "extras_summary.json").write_text(
        json.dumps(summary_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("=== 5A: HATÁRIDŐK ÖSSZESÍTÉS ===")
    print(f"Összes 'Határidő:' sor: {total_deadline_mentions}")
    for r in summary_payload["deadlines"]["by_category_total"]:
        print(f"  - {r['category']}: {r['count']} db ({r['share_pct']}%)")
    for r in rows_5a_min[:10]:
        print(
            f"  * {r['ministry']}: {r['total_tasks']} feladat | Azonnal: {r['azonnal_count']} ({r['azonnal_pct']}%) | "
            f"<=7 nap: {r['urgent_le7d_pct']}% | Medián naptári nap (>0): {r['median_calendar_days_gt0']}"
        )

    print("\n=== 5B: JOGFORRÁSOK ÉS ZÁRT HATÁROZATOK ===")
    for r in summary_payload["secrecy_and_instruments"]["instrument_tiers_total"]:
        print(f"  - {r['instrument_tier']}: {r['count']} db ({r['share_pct']}%)")
    print(f"Zárt / minősített napirendi pontok (teljes korpusz): {len(closed_items_list)} db")
    for ci in closed_items_list:
        print(f"  * [{ci['date']}] ({ci['subcategory']} | {ci['resolution_codes']}) {ci['primary_ministry']}: {ci['title'][:85]}")

    print("\n=== 5C: NAPIREND ELŐTT ===")
    print(
        f"Ülések 'Napirend előtt' szakasszal: {meetings_with_pre}/126 ({summary_payload['pre_agenda']['share_pct']}%), "
        f"összesen {len(preagenda_events_rows)} szóbeli megszólalás"
    )
    for t in summary_payload["pre_agenda"]["themes"]:
        print(f"  - Téma '{t['theme']}': {t['count']} db")

    print("\n=== 5D: PÉNZÜGYI TÉTELEK ===")
    print(
        f"Forintösszeget tartalmazó napirendi pontok: {len(budget_item_rows)} db "
        f"(operatív <=100 Mrd: {summary_payload['budget_mentions']['operational_items_le100bn']} db, "
        f"összegük: {summary_payload['budget_mentions']['operational_sum_bn_huf']} Mrd Ft; "
        f"makro >100 Mrd: {summary_payload['budget_mentions']['macro_items_gt100bn']} db)"
    )
    for r in rows_5d_min:
        print(
            f"  * {r['ministry']}: {r['monetized_items_count']} tétel | medián: {r['median_m_huf']} M Ft | "
            f"operatív összeg: {r['operational_sum_bn_huf']} Mrd Ft | max: {r['max_single_bn_huf']} Mrd Ft"
        )


if __name__ == "__main__":
    main()
