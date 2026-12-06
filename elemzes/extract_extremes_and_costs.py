"""Extremitások, miniszteri jelenlét, helyettesítések, nem-kormánytag résztvevők és adófizetői bérköltség kinyerése.

Bemenetek:
  - data/kormanyulesek_2010_2012_full_ocr.json.gz
  - data/cover_hires_ocr.json (200 DPI címlap-OCR mind a 126 üléshez)
  - data/orban_kormany_javadalmazas_2010_2026.json (törvényi illetmények, képviselői halmozás, KSH átlagbérek)
  - elemzes/kormanyulesek_2010_2012_temak.csv

Kimenetek (elemzes/):
  - stat_4a_miniszteri_jelenlet.csv        – Kormánytagok jelenléte, részidős jelenléte, hiányzásai, órái és bérköltsége
  - stat_4a_helyettesitesek_matrix.csv     – Miniszter × Helyettesítő államtitkár esetszámok (teljes + részidős)
  - stat_4a_helyettesitesek_lista.csv      – Minden egyes helyettesítési esemény pontos dátummal és típussal
  - stat_4b_nem_kormanytagok.csv           – Nem kormánytag résztvevők (címlapi állandó/helyettes + napirendi meghívottak)
  - stat_4c_ules_koltseg.csv               – Ülésenkénti időtartam (perc/óra), jelenlévők száma és adófizetői bérköltség
  - stat_4c_eves_koltseg.csv               – Éves összesített ülésezési óraszám és adófizetői bérköltség (+ 2026-os bérrel)
  - stat_4d_visszatero_ugyek.csv           – Legtöbbször visszatérő konkrét ügyek és témák
  - stat_4d_tarca_eredmenyesseg.csv        – Tárcánkénti elfogadási vs. elnapolási/levételi arányok
  - stat_4d_het_napjai.csv                 – Ülések megoszlása a hét napjai szerint
  - docs/data/extremes_summary.json        – Rekordok, helyettesítések és bérköltség összefoglaló a weboldalhoz
"""

from __future__ import annotations

import csv
import datetime
import gzip
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from elemzes.extract_deep_analytics import (
    classify_decision,
    extract_block_roles,
    split_into_agenda_blocks,
)

REPO_DIR = Path(__file__).resolve().parent.parent
ELEMZES_DIR = REPO_DIR / "elemzes"
DATA_DIR = REPO_DIR / "data"
DOCS_DATA_DIR = REPO_DIR / "docs" / "data"

FULL_OCR_GZ = DATA_DIR / "kormanyulesek_2010_2012_full_ocr.json.gz"
HIRES_COVER_JSON = DATA_DIR / "cover_hires_ocr.json"
REMUNERATION_JSON = DATA_DIR / "orban_kormany_javadalmazas_2010_2026.json"
TOPICS_CSV = ELEMZES_DIR / "kormanyulesek_2010_2012_temak.csv"

MONTHLY_WORK_HOURS = 174.0  # heti 40 munkaóra (~2088 óra/év / 12 hó)
EMPLOYER_TAX_MULT = 1.27    # 27% munkáltatói TB-járulék (2010–2011) / szociális hozzájárulási adó (2012)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return s.lower()


def load_remuneration_tables() -> tuple[dict[int, dict], dict]:
    raw = json.loads(REMUNERATION_JSON.read_text(encoding="utf-8"))
    by_year = {entry["ev"]: entry for entry in raw["eves_bontas"]}
    return by_year, raw


# ==============================================================================
# KORMÁNYTAGOK (14 MEGBÍZATÁS: 12 EGYÉNI SZEMÉLY, FELLEGI ÉS VARGA KÉT POSZTON)
# Az 'is_mp' jelzi, hogy az adott kormánytag 2010–2012-ben országgyűlési képviselőként
# a kormányzati illetményen (1 507 350 / 1 101 525 Ft) felül jogosult volt-e a
# képviselői alaptiszteletdíjra (+231 900 Ft/hó; 1990. évi LV. tv.).
# Nem volt OGY-képviselő: Pintér Sándor, Martonyi János, Fellegi Tamás,
# Réthelyi Miklós és Németh Lászlóné.
# ==============================================================================
CABINET_MANDATES = [
    {
        "id": "orban_viktor",
        "person": "Orbán Viktor",
        "office": "miniszterelnök",
        "short_label": "Orbán Viktor – miniszterelnök",
        "ministry": "ME",
        "start_idx": 1,
        "end_idx": 126,
        "pay_tier": "pm",
        "is_mp": True,
        "name_pat": r"orban\s*vik",
        "role_pat": r"^(?!.*semj)\bminiszterelnok\b(?!.{0,8}(?:[hkb]?[eo]ly|yette|heliet|bizt|seget|megb))",
    },
    {
        "id": "semjen_zsolt",
        "person": "Semjén Zsolt",
        "office": "miniszterelnök-helyettes, tárca nélküli miniszter",
        "short_label": "Semjén Zsolt – miniszterelnök-helyettes",
        "ministry": "MEH",
        "start_idx": 1,
        "end_idx": 126,
        "pay_tier": "minister",
        "is_mp": True,
        "name_pat": r"semj[ea]n",
        "role_pat": r"^(?!.*navracs).*miniszterelnok.{0,6}(?:helyettes|belyettes|kolyettes|heliet).{0,22}(?:nelk|uli|ora)",
    },
    {
        "id": "navracsics_tibor",
        "person": "Navracsics Tibor",
        "office": "közigazgatási és igazságügyi miniszter",
        "short_label": "Navracsics Tibor – KIM miniszter",
        "ministry": "KIM",
        "start_idx": 1,
        "end_idx": 126,
        "pay_tier": "minister",
        "is_mp": True,
        "name_pat": r"navracs",
        "role_pat": r"igazsagugyi\s+miniszter",
    },
    {
        "id": "pinter_sandor",
        "person": "Pintér Sándor",
        "office": "belügyminiszter",
        "short_label": "Pintér Sándor – belügyminiszter (BM)",
        "ministry": "BM",
        "start_idx": 1,
        "end_idx": 126,
        "pay_tier": "minister",
        "is_mp": False,
        "name_pat": r"pinter\s*s|pinter\b",
        "role_pat": r"\bbelugyminiszter",
    },
    {
        "id": "matolcsy_gyorgy",
        "person": "Matolcsy György",
        "office": "nemzetgazdasági miniszter",
        "short_label": "Matolcsy György – nemzetgazdasági miniszter (NGM)",
        "ministry": "NGM",
        "start_idx": 1,
        "end_idx": 126,
        "pay_tier": "minister",
        "is_mp": True,
        "name_pat": r"matolcs",
        "role_pat": r"nemzetgazd.{0,10}miniszter",
    },
    {
        "id": "hende_csaba",
        "person": "Hende Csaba",
        "office": "honvédelmi miniszter",
        "short_label": "Hende Csaba – honvédelmi miniszter (HM)",
        "ministry": "HM",
        "start_idx": 1,
        "end_idx": 126,
        "pay_tier": "minister",
        "is_mp": True,
        "name_pat": r"hende|hendu|ibnde",
        "role_pat": r"honvedelmi\s+miniszter",
    },
    {
        "id": "martonyi_janos",
        "person": "Martonyi János",
        "office": "külügyminiszter",
        "short_label": "Martonyi János – külügyminiszter (KÜM)",
        "ministry": "KÜM",
        "start_idx": 1,
        "end_idx": 126,
        "pay_tier": "minister",
        "is_mp": False,
        "name_pat": r"martony|marialj",
        "role_pat": r"\bkulugyminiszter",
    },
    {
        "id": "fazekas_sandor",
        "person": "Fazekas Sándor",
        "office": "vidékfejlesztési miniszter",
        "short_label": "Fazekas Sándor – vidékfejlesztési miniszter (VM)",
        "ministry": "VM",
        "start_idx": 1,
        "end_idx": 126,
        "pay_tier": "minister",
        "is_mp": True,
        "name_pat": r"fazek|faze[lgp]|fa\s*jekas|jos[eé]y\s+lesztesi",
        "role_pat": r"videkfejlesztesi\s+miniszter",
    },
    {
        "id": "rethelyi_miklos",
        "person": "Réthelyi Miklós",
        "office": "nemzeti erőforrás miniszter (2012. máj-ig)",
        "short_label": "Réthelyi Miklós – nemzeti erőforrás miniszter (NEFMI)",
        "ministry": "NEFMI/EMMI",
        "start_idx": 1,
        "end_idx": 99,
        "pay_tier": "minister",
        "is_mp": False,
        "name_pat": r"rethel",
        "role_pat": r"nemzeti\s+eroforras\s+miniszter",
    },
    {
        "id": "balog_zoltan",
        "person": "Balog Zoltán",
        "office": "emberi erőforrások minisztere (2012. máj-tól)",
        "short_label": "Balog Zoltán – emberi erőforrások minisztere (EMMI)",
        "ministry": "NEFMI/EMMI",
        "start_idx": 100,
        "end_idx": 126,
        "pay_tier": "minister",
        "is_mp": True,
        "name_pat": r"balog\s*z",
        "role_pat": r"emberi\s+eroforrasok\s+minisztere",
    },
    {
        "id": "fellegi_tamas_nfm",
        "person": "Fellegi Tamás",
        "office": "nemzeti fejlesztési miniszter (2011. dec-ig)",
        "short_label": "Fellegi Tamás – nemzeti fejlesztési miniszter (NFM)",
        "ministry": "NFM",
        "start_idx": 1,
        "end_idx": 77,
        "pay_tier": "minister",
        "is_mp": False,
        "name_pat": r"felleg|fellef",
        "role_pat": r"nemzeti\s+fejlesztesi\s+miniszter",
    },
    {
        "id": "nemeth_laszlone",
        "person": "Németh Lászlóné",
        "office": "nemzeti fejlesztési miniszter (2011. dec-től)",
        "short_label": "Németh Lászlóné – nemzeti fejlesztési miniszter (NFM)",
        "ministry": "NFM",
        "start_idx": 78,
        "end_idx": 126,
        "pay_tier": "minister",
        "is_mp": False,
        "name_pat": r"nemeth\s*laszlone",
        "role_pat": r"nemz.{0,5}\s+f[eo]jlesztesi\s+mi[ng]iszter",
    },
    {
        "id": "fellegi_tamas_tnm",
        "person": "Fellegi Tamás",
        "office": "tárca nélküli miniszter – IMF/EU (2011. dec – 2012. máj)",
        "short_label": "Fellegi Tamás – tárca nélküli miniszter (IMF/EU)",
        "ministry": "TNM",
        "start_idx": 78,
        "end_idx": 101,
        "pay_tier": "minister",
        "is_mp": False,
        "name_pat": r"felleg|felle[tf]|foldi.{0,12}nelkuli|^fel\s+s\s+s\s+nelkuli",
        "role_pat": r"^tar[cd]a\s+nelkuli\s+miniszter",
    },
    {
        "id": "varga_mihaly_tnm",
        "person": "Varga Mihály",
        "office": "tárca nélküli miniszter – IMF/EU (2012. jún-tól)",
        "short_label": "Varga Mihály – tárca nélküli miniszter (IMF/EU)",
        "ministry": "TNM",
        "start_idx": 102,
        "end_idx": 126,
        "pay_tier": "minister",
        "is_mp": True,
        "name_pat": r"varga\s*m",
        "role_pat": r"tar[cd]a\s+nelkuli\s+miniszter",
    },
]

# (id, név, tisztség, kategória, helyettesített_tárca, pay_tier, is_mp, regex)
COVER_NON_MINISTERS = [
    ("naszvadi_gyorgy", "Naszvadi György", "NGM államtitkár (államháztartás)", "Állandó kormányzati koordináció", None, "state_sec", False,
     r"nasz[vyzrfg]|masz[vyzr]|miszv|fanzv|nalsgy|olasgy|niszv|haszy|jsavaoi|nemzetgazdasagi\s+miniszterium\s+allamtitkara"),
    ("kovacs_zoltan", "Kovács Zoltán", "KIM kommunikációs államtitkár", "Állandó kormányzati koordináció", None, "state_sec", False,
     r"kovac|kovats|kovab|kovag|kovas|kovalt|kigvacs|kozigazgatasi\s+es\s+igazsagugyi\s+miniszterium\s+allamtitkara"),
    ("szijjarto_peter", "Szijjártó Péter", "miniszterelnöki biztos / KÜM–ME államtitkár", "Állandó kormányzati koordináció", None, "state_sec", True,
     r"szijj|szilf|szifj|szilj|sajj|votij|getj|gdti|eztjj|miniszterelnoki\s+biztos|usterelnoki\s+biztos|erelnoki\s+biztos"),
    ("varga_mihaly_at", "Varga Mihály (államtitkárként)", "Miniszterelnökséget vezető államtitkár (2012. máj-ig)", "Állandó kormányzati koordináció", None, "state_sec", True,
     r"varga|xar[bo]a|war[bp]a|yarpa|vagtsz|vatsa|elnokseget\s+vezeto\s+allamtitkar|iniszterelnokseget\s+vezeto"),
    ("lazar_janos", "Lázár János", "Miniszterelnökséget vezető államtitkár (2012. jún-tól)", "Állandó kormányzati koordináció", None, "state_sec", True,
     r"lazar|lazat|lasaf|kazar|bazar|elnokseget\s+vezeto\s+allamtitkar"),
    ("gal_andras_levente", "Gál András Levente", "KIM közigazgatási államtitkár (2011. nov-ig)", "Állandó kormányzati koordináció", None, "admin_sec", False,
     r"gal\s+an|gal\s+levente|kozigazgatasi\s+allamtitkar|igazsagugyi\s+miniszterium\s+kozigazgatasi"),
    ("biro_marcell", "Biró Marcell", "KIM közigazgatási államtitkár (2011. dec-től)", "Állandó kormányzati koordináció", None, "admin_sec", False,
     r"biro\s*m|biro\s*wf|kiroarc|igazsagugyi\s+miniszterium\s+kozigazgatasi"),
    ("nagy_anna", "Nagy Anna", "kormányszóvivő (2011. jún-ig)", "Állandó kormányzati koordináció", None, "dep_sec", False,
     r"nagy\s+a[ng]|kormanyszovivo|anyszovivo"),
    ("giro_szasz_andras", "Giró-Szász András", "kormányszóvivő (2011. szept-től)", "Állandó kormányzati koordináció", None, "dep_sec", False,
     r"giro|sire\s+zas|kormanyszovivo|zhany\s*szovivo|ormany\s*szovivo"),
    ("kumin_ferenc", "Kumin Ferenc", "Miniszterelnökség helyettes államtitkára", "Állandó kormányzati koordináció", None, "dep_sec", False,
     r"kumin|kuntir"),

    # Helyettesítő tárca-államtitkárok
    ("nemeth_zsolt_kum", "Németh Zsolt", "KÜM parlamenti államtitkár", "Miniszterhelyettesítő államtitkár", "KÜM", "state_sec", True,
     r"(?<!v\.\s)(?<!v\s)(?<!v\.)nemeth\s*[zxg$s]|nenzeth|nerueth|nermeth|memeth|nenteth|negteth|nemethdasi|yermetb|nemejes|nemyeg|umm?net|kulugyminiszterium\s+allamtitkara|kulf?ugyminiszterium\s+allamtitkara|hil[tu]gyminiszterium\s+allamtitkara"),
    ("gyori_eniko", "Győri Enikő", "KÜM EU-ügyekért felelős államtitkár", "Miniszterhelyettesítő államtitkár", "KÜM", "state_sec", False,
     r"gyor[it]\s+e[nt]ik"),
    ("molnar_agnes", "Molnár Ágnes", "NFM parlamenti államtitkár", "Miniszterhelyettesítő államtitkár", "NFM", "state_sec", True,
     r"molna|malrtar|melnar|muojf|mokeetz|azbti\s+fejlesztesi\s+miniszterium\s+allamtitkara|nemzeti\s+fe[jf]lesztesi\s+miniszterium\s+allamtitkara"),
    ("fonagy_janos", "Fónagy János", "NFM parlamenti államtitkár", "Miniszterhelyettesítő államtitkár", "NFM", "state_sec", True,
     r"fonagy"),
    ("volner_pal", "Völner Pál", "NFM infrastruktúráért felelős államtitkár", "Miniszterhelyettesítő államtitkár", "NFM", "state_sec", True,
     r"volner"),
    ("angyan_jozsef", "Ángyán József", "VM parlamenti államtitkár (2012. jan-ig)", "Miniszterhelyettesítő államtitkár", "VM", "state_sec", True,
     r"angya|arfgyan|hgyan\s+j|kntari"),
    ("v_nemeth_zsolt", "V. Németh Zsolt", "VM vidékfejlesztésért felelős államtitkár", "Miniszterhelyettesítő államtitkár", "VM", "state_sec", True,
     r"v\.\s*nemeth|v\s+nemeth"),
    ("illes_zoltan", "Illés Zoltán", "VM környezetügyért felelős államtitkár", "Miniszterhelyettesítő államtitkár", "VM", "state_sec", True,
     r"illes\s*z|iltes\s*[kz]|tites\s*z|kornyezetugyert\s+felelos"),
    ("budai_gyula", "Budai Gyula", "VM parlamenti államtitkár / kormánybiztos", "Miniszterhelyettesítő államtitkár", "VM", "state_sec", True,
     r"budai\s+gy"),
    ("kardevan_endre", "Kardeván Endre", "VM élelmiszerlánc-felügyeleti államtitkár", "Miniszterhelyettesítő államtitkár", "VM", "state_sec", False,
     r"kardevan|kirdovah|karogyen"),
    ("czervan_gyorgy", "Czerván György", "VM agrárgazdaságért felelős államtitkár", "Miniszterhelyettesítő államtitkár", "VM", "state_sec", True,
     r"c[zs]ervan"),
    ("simicsko_istvan", "Simicskó István", "HM parlamenti államtitkár", "Miniszterhelyettesítő államtitkár", "HM", "state_sec", True,
     r"simic|simig|simi\s+cek|gimics|bimfesk|kimfask|staicsk|stimiosk|sin\s+isr|siessenek|honvedelmi\s+miniszterium\s+allamtitkara|nonvedelaj\s+miniszterium"),
    ("vargha_tamas", "Vargha Tamás", "HM parlamenti államtitkár (2012. okt-tól)", "Miniszterhelyettesítő államtitkár", "HM", "state_sec", True,
     r"vargha\s+tamas"),
    ("retvari_bence", "Rétvári Bence", "KIM parlamenti államtitkár", "Miniszterhelyettesítő államtitkár", "KIM", "state_sec", True,
     r"retvar|retyar|rotyan|igazsagugyi\s+miniszterium\s+parlamenti"),
    ("repassy_robert", "Répássy Róbert", "KIM igazságügyért felelős államtitkár", "Miniszterhelyettesítő államtitkár", "KIM", "state_sec", True,
     r"repassy"),
    ("kontrat_karoly", "Kontrát Károly", "BM parlamenti államtitkár", "Miniszterhelyettesítő államtitkár", "BM", "state_sec", True,
     r"kontrat|kanttat|kontat|korizerol|ntrat\s+b|aptrak|belugyminiszterium\s+allamtitkara|belugyminiszterium\s+parlamenti"),
    ("tallai_andras", "Tállai András", "BM önkormányzati államtitkár", "Miniszterhelyettesítő államtitkár", "BM", "state_sec", True,
     r"tallai"),
    ("csefalvay_zoltan", "Cséfalvay Zoltán", "NGM parlamenti és gazdaságstratégiai államtitkár", "Miniszterhelyettesítő államtitkár", "NGM", "state_sec", False,
     r"csefal|parlamenti\s+es\s+gazdasag"),
    ("halasz_janos", "Halász János", "NEFMI/EMMI parlamenti államtitkár", "Miniszterhelyettesítő államtitkár", "NEFMI/EMMI", "state_sec", True,
     r"halasz|halado|elasz|hasznos.{0,20}eroforras|eroforras\s+miniszterium\s+allamtitkara|eroforras\s+miniszterium\s+parlamenti|eroforrasok\s+miniszteriumanak\s+allamtitkara"),
    ("hoffmann_rozsa", "Hoffmann Rózsa", "NEFMI/EMMI oktatásért felelős államtitkár", "Miniszterhelyettesítő államtitkár", "NEFMI/EMMI", "state_sec", True,
     r"hoffm|hafftn|hoffit"),
    ("soltesz_miklos", "Soltész Miklós", "NEFMI/EMMI szociális államtitkár", "Miniszterhelyettesítő államtitkár", "NEFMI/EMMI", "state_sec", True,
     r"soltesz|soltasi"),

    # Eseti címlapi vendégek
    ("schmitt_pal", "Schmitt Pál", "köztársasági elnök", "Közjogi méltóság / független vezető", None, "external", False,
     r"schmitt\s+pal|koztarsasagi\s+elnok"),
    ("robak_ferenc", "Robák Ferenc", "EU-elnökségi kormánybiztos", "Kormánybiztos / miniszterelnöki megbízott", None, "dep_sec", False,
     r"robak|rorhek"),
    ("papcsak_ferenc", "Papcsák Ferenc", "elszámoltatási kormánybiztos", "Kormánybiztos / miniszterelnöki megbízott", None, "dep_sec", True,
     r"papcsak"),
    ("bakondi_gyorgy", "Bakondi György", "katasztrófavédelmi kormánybiztos (MAL Zrt.)", "Kormánybiztos / miniszterelnöki megbízott", None, "dep_sec", False,
     r"bakondi"),
    ("lasztovicza_jeno", "Lasztovicza Jenő", "Veszprém Megyei Közgyűlés elnöke", "Önkormányzati / kamara / sportvezető", None, "external", False,
     r"lasztovicza"),
    ("ekes_jozsef", "Ékes József", "országgyűlési képviselő", "Önkormányzati / kamara / sportvezető", None, "external", True,
     r"ekes\s+jozsef"),
]

BODY_GUEST_PATTERNS = [
    ("Hoffmann Rózsa", "oktatásért / köznevelésért felelős államtitkár (NEFMI/EMMI)", "Szakállamtitkár (napirendi meghívott)",
     r"hoffmann\s+rozsa|(?:eroforras|eroforrasok)\s+miniszteriuma?(?:nak)?\s+oktatasert\s+felelos\s+allamtitkar"),
    ("Szócska Miklós", "egészségügyért felelős államtitkár (NEFMI/EMMI)", "Szakállamtitkár (napirendi meghívott)",
     r"szocska|(?:eroforras|eroforrasok)\s+miniszteriuma?(?:nak)?\s+egeszsegugyert\s+felelos\s+allamtitkar"),
    ("Soltész Miklós", "szociális, család- és ifjúságügyért felelős államtitkár", "Szakállamtitkár (napirendi meghívott)",
     r"soltesz\s+miklos|szocialis.{0,15}ifjusagugyert\s+felelos\s+allamtitkar"),
    ("Győri Enikő", "EU-ügyekért felelős államtitkár (KÜM)", "Szakállamtitkár (napirendi meghívott)",
     r"gyori\s+eniko|europai\s+unios\s+ugyekert\s+felelos\s+allamtitkar"),
    ("Répássy Róbert", "igazságügyért felelős államtitkár (KIM)", "Szakállamtitkár (napirendi meghívott)",
     r"repassy|igazsagugyert\s+felelos\s+allamtitkar"),
    ("Kovács Zoltán (területi közig.)", "területi közigazgatásért és választásokért felelős államtitkár (KIM)", "Szakállamtitkár (napirendi meghívott)",
     r"teruleti\s+kozigazgatasert\s+es\s+valasztasokert\s+felelos\s+allamtitkar"),
    ("Bencsik János / Kovács Pál", "klíma- és energiaügyekért felelős államtitkár (NFM)", "Szakállamtitkár (napirendi meghívott)",
     r"klima[\s\-]*es\s+energiaugyekert\s+felelos\s+allamtitkar"),
    ("Völner Pál", "infrastruktúráért felelős államtitkár (NFM)", "Szakállamtitkár (napirendi meghívott)",
     r"volner\s+pal|infrastrukturaert\s+felelos\s+allamtitkar"),
    ("Tállai András", "önkormányzati államtitkár (BM)", "Szakállamtitkár (napirendi meghívott)",
     r"tallai\s+andras|onkormanyzat(?:okert|i)\s+(?:felelos\s+)?allamtitkar"),
    ("Czomba Sándor", "foglalkoztatáspolitikáért felelős államtitkár (NGM)", "Szakállamtitkár (napirendi meghívott)",
     r"czomba|foglalkoztataspolitikaert\s+felelos\s+allamtitkar|foglalkonataolitikaert"),

    ("Tarlós István", "Budapest főpolgármestere", "Önkormányzati / kamara / sportvezető",
     r"tarlos\s+istvan|budapest\s+fopolgarmestere"),
    ("Fürjes Balázs", "kiemelt budapesti beruházásokért felelős kormánybiztos", "Kormánybiztos / miniszterelnöki megbízott",
     r"furjes\s+balazs|kiemelt\s+(?:jelentosegu\s+)?budapesti\s+beruhazasok"),
    ("Selmeczi Gabriella", "nyugdíjvédelmi miniszterelnöki megbízott", "Kormánybiztos / miniszterelnöki megbízott",
     r"selmeczi\s+gabriella|nyugdijvedelmi\s+miniszterelnoki\s+megbizott"),
    ("Szalai Annamária", "Nemzeti Média- és Hírközlési Hatóság (NMHH) elnöke", "Közjogi méltóság / független vezető",
     r"szalai\s+annamaria|szalaj\s+artg|media[\s\-]*es\s+hirkozlesi\s+hatosag\s+elnoke"),
    ("Simor András", "a Magyar Nemzeti Bank (MNB) elnöke", "Közjogi méltóság / független vezető",
     r"simor\s+andras|magyar\s+nemzeti\s+bank\s+elnoke|magyar\s+agehuzet"),
    ("Szász Károly", "a Pénzügyi Szervezetek Állami Felügyelete (PSZÁF) elnöke", "Közjogi méltóság / független vezető",
     r"szasz\s+karoly|penzugyi\s+szervezetek\s+allami\s+felugyelete\s+elnoke"),
    ("Borkai Zsolt", "a Magyar Olimpiai Bizottság (MOB) elnöke", "Önkormányzati / kamara / sportvezető",
     r"borkai\s+zsolt|magyar\s+olimpiai\s+bizottsag\s+elnoke"),
    ("Andrew G. Vajna", "a nemzeti filmipar megújításáért felelős kormánybiztos", "Kormánybiztos / miniszterelnöki megbízott",
     r"andrew\s+g\.?\s*vajna|filha?ipar\s+megujitasaert|filmipar\s+megujitasaert"),
    ("Baán László", "az új nemzeti közgyűjteményi épületegyüttesért (Múzeumi Negyed) felelős kormánybiztos", "Kormánybiztos / miniszterelnöki megbízott",
     r"baan\s+laszlo|nemzeti\s+kozgyujtemenyi\s+epuletegyuttes"),
    ("Ókovács Szilveszter", "a Magyar Állami Operaház kormánybiztosa", "Kormánybiztos / miniszterelnöki megbízott",
     r"okovacs\s+szilveszter|magyar\s+allami\s+operahaz"),
    ("Vígh László", "kiemelt sportlétesítmény-fejlesztésekért felelős kormánybiztos", "Kormánybiztos / miniszterelnöki megbízott",
     r"vigh\s+laszlo|kiemelt\s+sportletesitmeny"),
    ("Fekete György", "a Magyar Művészeti Akadémia (MMA) elnöke", "Közjogi méltóság / független vezető",
     r"magyar\s+muveszeti\s+akademia\s+elnoke"),
    ("Gottfried Péter", "miniszterelnöki főtanácsadó (EU-ügyek)", "Kormánybiztos / miniszterelnöki megbízott",
     r"gottfried\s+peter|sottfried\s+peter"),
    ("Papcsák Ferenc / Budai Gyula", "elszámoltatási és korrupcióellenes kormánybiztos", "Kormánybiztos / miniszterelnöki megbízott",
     r"papcsak\s+ferenc|elszamoltatasi\s+es.*kormanybiztos|budai\s+gyula\s+kormany"),
    ("Robák Ferenc", "EU-elnökségi operatív kormánybiztos", "Kormánybiztos / miniszterelnöki megbízott",
     r"robak\s+ferenc|robak\s+tlherk"),
    ("Polt Péter", "legfőbb ügyész", "Közjogi méltóság / független vezető",
     r"polt\s+peter|legfobb\s+ugyesz"),
    ("Handó Tünde", "az Országos Bírói Hivatal (OBH) elnöke", "Közjogi méltóság / független vezető",
     r"orszagos\s+biroi\s+hivatal\s+elnoke"),
    ("Pálinkás József", "a Magyar Tudományos Akadémia (MTA) elnöke", "Közjogi méltóság / független vezető",
     r"palinkas\s+jozsef|magyar\s+tudomanyos\s+akademia\s+elnoke"),
    ("Vukovich Gabriella", "a Központi Statisztikai Hivatal (KSH) elnöke", "Közjogi méltóság / független vezető",
     r"kozponti\s+statisztikai\s+hivatal\s+elnoke|stajisstikai"),
    ("Járai Zsigmond, Parragh László, Szapáry György", "gazdasági tanácsadók / MKIK elnöke (2010-es gazdasági akcióterv)", "Önkormányzati / kamara / sportvezető",
     r"jarai\s+zsigmond|parragh\s+laszlo"),
    ("Győrffy Balázs", "a Magyar Agrárkamara elnöke", "Önkormányzati / kamara / sportvezető",
     r"magyar\s+agrarkamara\s+elnoke"),
    ("Zumbok Ferenc / L. Simon László", "a budai Várnegyed és az Esterházy-kastély kormánybiztosa", "Kormánybiztos / miniszterelnöki megbízott",
     r"zumbok\s+ferenc|budai\s+varnegyed"),
    ("Tarlós / Vitézy (közösségi közlekedés)", "közösségi közlekedés átalakításáért felelős kormánybiztos", "Kormánybiztos / miniszterelnöki megbízott",
     r"kozossegi\s+kozlekedes\s+atalakitasaval\s+kapcsolatos\s+feladatok"),
    ("Horváth László", "Nemzeti Lovas Stratégiáért felelős miniszterelnöki megbízott", "Kormánybiztos / miniszterelnöki megbízott",
     r"nemzeti\s+lovas\s+strategia"),
    ("Tiffán Zsolt", "országgyűlési képviselő (Ős-Dráva Program)", "Önkormányzati / kamara / sportvezető",
     r"tiffan\s+zsolt"),
]


def monthly_pay_for_tier(by_year: dict[int, dict], year: int, pay_tier: str, is_mp: bool) -> tuple[int, int]:
    """Visszaadja (kormányzati_alapilletmény, összesített_bruttó_képviselői_alapdíjjal) Ft/hó értéket."""
    yr_data = by_year[year]
    if pay_tier == "pm":
        pm = yr_data["miniszterelnok"]
        gov = pm.get("kormanyzati_illetmeny") or pm.get("kormanyzati_illetmeny_marciustol")
        mp_fee = pm.get("kepviseloi_alaptiszteletdij") or pm.get("kepviseloi_alaptiszteletdij_marciustol", 0)
        return gov, gov + (mp_fee if is_mp else 0)
    if pay_tier == "minister":
        mn = yr_data["miniszter"]
        gov = mn.get("kormanyzati_illetmeny") or mn.get("kormanyzati_illetmeny_altalanos")
        mp_fee = mn.get("kepviseloi_alaptiszteletdij") or mn.get("kepviseloi_alaptiszteletdij_marciustol", 0)
        return gov, gov + (mp_fee if is_mp else 0)
    if pay_tier in ("state_sec", "admin_sec"):
        at = yr_data["allamtitkar"]
        gov = at.get("kormanyzati_illetmeny")
        if pay_tier == "admin_sec":
            return gov, gov  # közigazgatási államtitkár nem lehet OGY-képviselő
        mp_fee = at.get("kepviseloi_alaptiszteletdij") or at.get("kepviseloi_alaptiszteletdij_marciustol", 0)
        return gov, gov + (mp_fee if is_mp else 0)
    if pay_tier == "dep_sec":
        hat = yr_data["helyettes_allamtitkar"]
        val = hat.get("kormanyzati_illetmeny")
        if isinstance(val, int):
            return val, val
        return 1_700_000, 1_700_000  # 2026-os sáv közepe (1,3–2,1 M Ft)
    return 0, 0


def _hm_to_hours(h_str: str, m_str: str | None) -> float:
    h = int(h_str)
    if m_str is None:
        m = 0
    else:
        m_clean = m_str.replace("!", "1").replace("J", "1").replace("O", "0").replace("o", "0")
        digits = re.sub(r"\D", "", m_clean)
        m = int(digits) if digits else 0
    return h + m / 60.0


def parse_exact_duration(idx: int, hires_txt: str, full_cover_txt: str) -> dict:
    lines = [ln.strip() for ln in hires_txt.splitlines() if ln.strip()]
    dur_chunk = ""
    for li, ln in enumerate(lines):
        nl = norm(ln)
        if "kormanyules" in nl and ("ora" in nl or "tartott" in nl):
            dur_chunk = " ".join(lines[li : min(len(lines), li + 3)])
            break
    if not dur_chunk:
        for ln in full_cover_txt.splitlines():
            nl = norm(ln)
            if "kormanyules" in nl and ("ora" in nl or "tartott" in nl):
                dur_chunk = ln
                break

    nd = norm(dur_chunk)
    seg_pat = re.compile(
        r"(\d{1,2})\s*\.?\s*ora(?:\s+([0-9!jo]{1,2})\s*perc)?(?:tol|\b\s*tol)"
        r".*?"
        r"(?:masnap\s+|201\d\.\s*[a-z]+\s*\d{1,2}\.\s*napjan\s+)?"
        r"(\d{1,2})\s*\.?\s*ora(?:\s+([0-9!jo]{1,2})\s*perc)?(?:ig|\b\s*ig)"
    )

    last_tartott = nd.rfind("tartott")
    target = nd[: last_tartott + 10] if last_tartott != -1 else ""

    segments: list[tuple[float, float]] = []
    for m in seg_pat.finditer(target):
        sh = _hm_to_hours(m.group(1), m.group(2))
        eh = _hm_to_hours(m.group(3), m.group(4))
        if 5.0 <= sh <= 21.0 and 0.0 <= eh <= 24.0:
            if eh < sh:
                eh += 24.0
            dur = eh - sh
            if 0.08 <= dur <= 18.0:
                segments.append((sh, eh))

    if segments:
        total_hours = sum(eh - sh for sh, eh in segments)
        return {
            "measured": True,
            "duration_hours": round(total_hours, 4),
            "duration_minutes": int(round(total_hours * 60)),
            "start_hour": round(segments[0][0], 3),
            "end_hour": round(segments[-1][1], 3),
            "segments_count": len(segments),
            "raw_note": dur_chunk.strip(),
        }

    return {
        "measured": False,
        "duration_hours": None,
        "duration_minutes": None,
        "start_hour": None,
        "end_hour": None,
        "segments_count": 0,
        "raw_note": "",
    }


def format_hm(hours_val: float) -> str:
    mins = int(round(hours_val * 60))
    h, m = divmod(mins, 60)
    if h == 0:
        return f"{m} perc"
    if m == 0:
        return f"{h} óra"
    return f"{h} óra {m} perc"


def format_clock(h_float: float) -> str:
    mins = int(round(h_float * 60))
    day_plus = ""
    if mins >= 24 * 60:
        mins -= 24 * 60
        day_plus = " (másnap)"
    h, m = divmod(mins, 60)
    return f"{h:02d}:{m:02d}{day_plus}"


def get_cover_attendee_lines(hires_txt: str, full_cover_txt: str) -> tuple[list[str], list[str]]:
    out = []
    for txt in (hires_txt, full_cover_txt):
        lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
        st = 0
        for li, ln in enumerate(lines):
            nl = norm(ln)
            if re.search(r"jelen\s*v|telen\s*v|je\s+oltak|orban\s*vik|schmitt\s+pal", nl):
                st = li
                break
        cleaned = [
            ln for ln in lines[st:]
            if not re.search(r"kormanyules.*tartott|^napirend\s+elott|^1\.\s+eloterjesztes|^budapest,", norm(ln))
        ]
        out.append(cleaned)
    return out[0], out[1]


def line_is_partial(nl: str) -> bool:
    return bool(
        re.search(
            r"oratol|oraig|perctol|percig|ponttol|pontig|tavozott|tavol\s+volt|napirendi\s+pont\s+targyalasa",
            nl,
        )
    )


def main() -> None:
    ELEMZES_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DATA_DIR.mkdir(parents=True, exist_ok=True)

    rem_by_year, _ = load_remuneration_tables()
    full_meetings = json.loads(gzip.open(FULL_OCR_GZ, "rt", encoding="utf-8").read())
    hires_covers = json.loads(HIRES_COVER_JSON.read_text(encoding="utf-8"))

    topics_by_idx: dict[int, int] = {}
    with TOPICS_CSV.open("r", encoding="utf-8") as f:
        for r_idx, row in enumerate(csv.DictReader(f), 1):
            topics_by_idx[r_idx] = int(row["topics_count"])

    meeting_durations: dict[int, dict] = {}
    measured_2010 = []
    for idx, m in enumerate(full_meetings, 1):
        is_multi = m["start_date"] != m["end_date"]
        f_cover = next((p["text"] for p in m["pages"] if p.get("is_cover")), m["pages"][0]["text"])
        d_info = parse_exact_duration(idx, hires_covers[str(idx)], f_cover)
        d_info["pages_count"] = len(m["pages"])
        d_info["topics_count"] = topics_by_idx.get(idx, 1)
        d_info["is_multi_day"] = is_multi
        meeting_durations[idx] = d_info
        if d_info["measured"] and m["year"] == 2010:
            measured_2010.append((d_info["pages_count"], d_info["duration_hours"]))

    avg_hr_per_page_2010 = sum(h for _, h in measured_2010) / max(1, sum(p for p, _ in measured_2010))
    for idx, d_info in meeting_durations.items():
        if not d_info["measured"]:
            est = max(1.25, min(14.0, 1.0 + d_info["pages_count"] * avg_hr_per_page_2010 * 0.85))
            if d_info["is_multi_day"]:
                est = max(est, 11.0)
            d_info["effective_hours"] = round(est, 2)
        else:
            d_info["effective_hours"] = round(d_info["duration_hours"], 4)

    mandate_stats = {
        cm["id"]: {
            **cm,
            "active_meetings": 0,
            "present_full": 0,
            "present_partial": 0,
            "absent_substituted": 0,
            "absent_unsubstituted": 0,
            "hours_measured": 0.0,
            "hours_total_est": 0.0,
            "gov_only_gross_huf": 0.0,
            "with_mp_gross_huf": 0.0,
            "employer_total_huf": 0.0,
            "counterfactual_2026_employer_huf": 0.0,
        }
        for cm in CABINET_MANDATES
    }

    non_min_cover_counts = Counter()
    non_min_cover_hours = defaultdict(float)
    substitution_matrix: dict[tuple[str, str], dict] = {}
    substitution_events: list[dict] = []
    meeting_cost_rows: list[dict] = []

    ministry_to_subs: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for sid, sname, soffice, scat, smin, _, _, spat in COVER_NON_MINISTERS:
        if smin:
            ministry_to_subs[smin].append((sid, sname, spat))

    body_guest_meetings: dict[str, set[int]] = defaultdict(set)
    body_guest_mentions = Counter()
    body_guest_meta: dict[str, tuple[str, str]] = {}
    per_meeting_body_guests: dict[int, set[str]] = defaultdict(set)

    for idx, m in enumerate(full_meetings, 1):
        for p in m["pages"]:
            if p.get("is_cover"):
                continue
            lines = [ln.strip() for ln in p["text"].splitlines() if ln.strip()]
            for li, ln in enumerate(lines):
                if re.search(r"megh[ií]vott", ln, re.I):
                    nxt = lines[li + 1] if li + 1 < len(lines) else ""
                    comb = norm(ln + " " + nxt)
                    for gname, goffice, gcat, gpat in BODY_GUEST_PATTERNS:
                        body_guest_meta[gname] = (goffice, gcat)
                        if re.search(gpat, comb):
                            body_guest_meetings[gname].add(idx)
                            body_guest_mentions[gname] += 1
                            per_meeting_body_guests[idx].add(gname)

    for idx, m in enumerate(full_meetings, 1):
        yr = m["year"]
        f_cover = next((p["text"] for p in m["pages"] if p.get("is_cover")), m["pages"][0]["text"])
        h_lines, f_lines = get_cover_attendee_lines(hires_covers[str(idx)], f_cover)
        all_lines_norm = [norm(ln) for ln in (h_lines + f_lines)]
        h_lines_norm = [norm(ln) for ln in h_lines]
        dur_info = meeting_durations[idx]
        eff_hrs = dur_info["effective_hours"]
        meas_hrs = dur_info["duration_hours"] or 0.0

        present_non_min_ids: set[str] = set()
        partial_non_min_ids: set[str] = set()
        for sid, sname, soffice, scat, smin, _, _, spat in COVER_NON_MINISTERS:
            if sid == "varga_mihaly_at" and idx >= 102:
                continue
            if sid == "lazar_janos" and idx < 102:
                continue
            if sid == "gal_andras_levente" and idx >= 77:
                continue
            if sid == "biro_marcell" and idx < 77:
                continue
            if sid == "nagy_anna" and idx >= 56:
                continue
            if sid == "giro_szasz_andras" and idx < 66:
                continue

            matched_line = None
            for nl in all_lines_norm:
                if sid == "kovacs_zoltan" and re.search(r"retvar|retyar|rotyan|repassy|parlamenti", nl):
                    continue
                if sid == "naszvadi_gyorgy" and re.search(r"csefal|parlamenti\s+es\s+gazdasag", nl):
                    continue
                if re.search(spat, nl):
                    matched_line = nl
                    break
            if matched_line is not None:
                present_non_min_ids.add(sid)
                if any(re.search(spat, nl) and line_is_partial(nl) for nl in h_lines_norm):
                    partial_non_min_ids.add(sid)

        hende_subbed_kum = any("helyettesito jogkorben" in nl for nl in all_lines_norm)

        ministers_present_count = 0
        ministers_absent_count = 0
        min_gov_gross = 0.0
        min_with_mp_gross = 0.0
        min_2026_with_mp_gross = 0.0

        for cm in CABINET_MANDATES:
            if not (cm["start_idx"] <= idx <= cm["end_idx"]):
                continue
            st = mandate_stats[cm["id"]]
            st["active_meetings"] += 1

            is_present = False
            is_partial = False
            for nl in all_lines_norm:
                has_own_name = bool(re.search(cm["name_pat"], nl))
                is_sec_or_ministry_line = bool(re.search(r"miniszterium|allamtitkar|helyettesito\s+jogkorben", nl))
                if cm["id"] in ("fellegi_tamas_tnm", "varga_mihaly_tnm") and re.search(r"semj|helyettes", nl):
                    continue
                if has_own_name and not re.search(r"helyettesito\s+jogkorben", nl):
                    is_present = True
                    if line_is_partial(nl):
                        is_partial = True
                elif not is_sec_or_ministry_line and re.search(cm["role_pat"], nl):
                    is_present = True
                    if line_is_partial(nl):
                        is_partial = True

            min_subs_present = [
                (sid, sname, sid in partial_non_min_ids)
                for sid, sname, _ in ministry_to_subs.get(cm["ministry"], [])
                if sid in present_non_min_ids
            ]
            if is_present and any(is_sub_part for _, _, is_sub_part in min_subs_present):
                is_partial = True

            att_weight = 0.0
            if is_present:
                ministers_present_count += 1
                if is_partial:
                    st["present_partial"] += 1
                    att_weight = 0.62
                    for sid, sname, _ in min_subs_present:
                        key = (cm["short_label"], sname)
                        rec = substitution_matrix.setdefault(
                            key, {"full_count": 0, "partial_count": 0, "ministry": cm["ministry"]}
                        )
                        rec["partial_count"] += 1
                        substitution_events.append(
                            {
                                "meeting_index": idx,
                                "date": m["start_date"],
                                "minister": cm["person"],
                                "minister_label": cm["short_label"],
                                "ministry": cm["ministry"],
                                "substitute": sname,
                                "type": "Részidős váltás ülés közben",
                            }
                        )
                else:
                    st["present_full"] += 1
                    att_weight = 1.0
            else:
                ministers_absent_count += 1
                if min_subs_present or (cm["id"] == "martonyi_janos" and hende_subbed_kum):
                    st["absent_substituted"] += 1
                    sub_list = (
                        [("hende_csaba_sub", "Hende Csaba (helyettesítő jogkörben)", False)]
                        if (cm["id"] == "martonyi_janos" and hende_subbed_kum and not min_subs_present)
                        else min_subs_present
                    )
                    for sid, sname, _ in sub_list:
                        key = (cm["short_label"], sname)
                        rec = substitution_matrix.setdefault(
                            key, {"full_count": 0, "partial_count": 0, "ministry": cm["ministry"]}
                        )
                        rec["full_count"] += 1
                        substitution_events.append(
                            {
                                "meeting_index": idx,
                                "date": m["start_date"],
                                "minister": cm["person"],
                                "minister_label": cm["short_label"],
                                "ministry": cm["ministry"],
                                "substitute": sname,
                                "type": "Teljes ülésen helyettesítés",
                            }
                        )
                else:
                    st["absent_unsubstituted"] += 1

            person_hrs = eff_hrs * att_weight
            st["hours_measured"] += meas_hrs * att_weight
            st["hours_total_est"] += person_hrs

            gov_m, tot_m = monthly_pay_for_tier(rem_by_year, yr, cm["pay_tier"], cm["is_mp"])
            _, tot_2026_m = monthly_pay_for_tier(rem_by_year, 2026, cm["pay_tier"], cm["is_mp"])

            cg = person_hrs * (gov_m / MONTHLY_WORK_HOURS)
            ct = person_hrs * (tot_m / MONTHLY_WORK_HOURS)
            c26 = person_hrs * (tot_2026_m / MONTHLY_WORK_HOURS)

            st["gov_only_gross_huf"] += cg
            st["with_mp_gross_huf"] += ct
            st["employer_total_huf"] += ct * EMPLOYER_TAX_MULT
            st["counterfactual_2026_employer_huf"] += c26 * 1.13  # 2026-ban 13% szocho

            min_gov_gross += cg
            min_with_mp_gross += ct
            min_2026_with_mp_gross += c26

        others_gov_gross = 0.0
        others_with_mp_gross = 0.0
        others_2026_gross = 0.0
        for sid, sname, soffice, scat, smin, stier, smp, _ in COVER_NON_MINISTERS:
            if sid in present_non_min_ids:
                non_min_cover_counts[sid] += 1
                w = 0.55 if sid in partial_non_min_ids else 1.0
                ph = eff_hrs * w
                non_min_cover_hours[sid] += ph
                if stier != "external":
                    gm, tm = monthly_pay_for_tier(rem_by_year, yr, stier, smp)
                    _, tm26 = monthly_pay_for_tier(rem_by_year, 2026, stier, smp)
                    others_gov_gross += ph * (gm / MONTHLY_WORK_HOURS)
                    others_with_mp_gross += ph * (tm / MONTHLY_WORK_HOURS)
                    others_2026_gross += ph * (tm26 / MONTHLY_WORK_HOURS)

        bg_count = len(per_meeting_body_guests[idx])
        gm_sec, tm_sec = monthly_pay_for_tier(rem_by_year, yr, "state_sec", False)
        _, tm_sec26 = monthly_pay_for_tier(rem_by_year, 2026, "state_sec", False)
        others_gov_gross += bg_count * 0.75 * (gm_sec / MONTHLY_WORK_HOURS)
        others_with_mp_gross += bg_count * 0.75 * (tm_sec / MONTHLY_WORK_HOURS)
        others_2026_gross += bg_count * 0.75 * (tm_sec26 / MONTHLY_WORK_HOURS)

        all_gov_gross = min_gov_gross + others_gov_gross
        all_with_mp_gross = min_with_mp_gross + others_with_mp_gross
        all_employer = all_with_mp_gross * EMPLOYER_TAX_MULT
        all_2026_employer = (min_2026_with_mp_gross + others_2026_gross) * 1.13

        meeting_cost_rows.append(
            {
                "meeting_index": idx,
                "year": yr,
                "start_date": m["start_date"],
                "date_label": m["date_label"],
                "is_multi_day": dur_info["is_multi_day"],
                "measured_duration": dur_info["measured"],
                "duration_hours": round(eff_hrs, 2),
                "duration_minutes": int(round(eff_hrs * 60)),
                "start_clock": format_clock(dur_info["start_hour"]) if dur_info["start_hour"] is not None else "",
                "end_clock": format_clock(dur_info["end_hour"]) if dur_info["end_hour"] is not None else "",
                "topics_count": dur_info["topics_count"],
                "pages_count": dur_info["pages_count"],
                "ministers_present": ministers_present_count,
                "ministers_absent": ministers_absent_count,
                "non_ministers_cover": len(present_non_min_ids),
                "body_guests_count": bg_count,
                "ministers_gov_gross_huf": round(min_gov_gross),
                "ministers_total_gross_huf": round(min_with_mp_gross),
                "ministers_employer_huf": round(min_with_mp_gross * EMPLOYER_TAX_MULT),
                "all_gov_gross_huf": round(all_gov_gross),
                "all_total_gross_huf": round(all_with_mp_gross),
                "all_employer_huf": round(all_employer),
                "counterfactual_2026_employer_huf": round(all_2026_employer),
                "cost_per_topic_employer_huf": round(all_employer / max(1, dur_info["topics_count"])),
            }
        )

    # 4A-1: Miniszteri jelenlét és bérköltség
    min_rows = []
    for cm in CABINET_MANDATES:
        st = mandate_stats[cm["id"]]
        act = st["active_meetings"]
        pres_tot = st["present_full"] + st["present_partial"]
        abs_tot = st["absent_substituted"] + st["absent_unsubstituted"]
        gov_m, tot_m = monthly_pay_for_tier(rem_by_year, 2011, cm["pay_tier"], cm["is_mp"])
        min_rows.append(
            {
                "mandate_id": cm["id"],
                "person": cm["person"],
                "office": cm["office"],
                "short_label": cm["short_label"],
                "ministry": cm["ministry"],
                "is_mp": cm["is_mp"],
                "active_meetings": act,
                "present_full": st["present_full"],
                "present_partial": st["present_partial"],
                "present_total": pres_tot,
                "absent_substituted": st["absent_substituted"],
                "absent_unsubstituted": st["absent_unsubstituted"],
                "absent_total": abs_tot,
                "attendance_pct": round(100.0 * pres_tot / max(1, act), 1),
                "hours_measured": round(st["hours_measured"], 1),
                "hours_total_est": round(st["hours_total_est"], 1),
                "gov_monthly_huf": gov_m,
                "total_monthly_with_mp_huf": tot_m,
                "hourly_employer_huf": round((tot_m / MONTHLY_WORK_HOURS) * EMPLOYER_TAX_MULT),
                "gov_only_gross_huf": round(st["gov_only_gross_huf"]),
                "with_mp_gross_huf": round(st["with_mp_gross_huf"]),
                "total_employer_huf": round(st["employer_total_huf"]),
                "counterfactual_2026_employer_huf": round(st["counterfactual_2026_employer_huf"]),
            }
        )

    with (ELEMZES_DIR / "stat_4a_miniszteri_jelenlet.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(min_rows[0].keys()))
        w.writeheader()
        w.writerows(min_rows)

    # 4A-2: Helyettesítési mátrix és eseménylista
    sub_mat_rows = [
        {
            "minister_label": min_lbl,
            "ministry": info["ministry"],
            "substitute_name": sub_name,
            "full_substitutions": info["full_count"],
            "partial_substitutions": info["partial_count"],
            "total_substitutions": info["full_count"] + info["partial_count"],
        }
        for (min_lbl, sub_name), info in sorted(
            substitution_matrix.items(),
            key=lambda kv: -(kv[1]["full_count"] + kv[1]["partial_count"]),
        )
    ]

    with (ELEMZES_DIR / "stat_4a_helyettesitesek_matrix.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(sub_mat_rows[0].keys()))
        w.writeheader()
        w.writerows(sub_mat_rows)

    with (ELEMZES_DIR / "stat_4a_helyettesitesek_lista.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(substitution_events[0].keys()))
        w.writeheader()
        w.writerows(substitution_events)

    # 4B: Nem kormánytag résztvevők
    non_min_rows = []
    for sid, sname, soffice, scat, _, _, _, _ in COVER_NON_MINISTERS:
        cnt = non_min_cover_counts[sid]
        if cnt == 0:
            continue
        non_min_rows.append(
            {
                "name": sname,
                "office": soffice,
                "category": scat,
                "source_type": "Címlapi jelenléti ív",
                "meetings_count": cnt,
                "mentions_count": cnt,
                "hours_est": round(non_min_cover_hours[sid], 1),
            }
        )
    for gname, mts in sorted(body_guest_meetings.items(), key=lambda kv: (-len(kv[1]), -body_guest_mentions[kv[0]])):
        goffice, gcat = body_guest_meta[gname]
        non_min_rows.append(
            {
                "name": gname,
                "office": goffice,
                "category": gcat,
                "source_type": "Napirendi ponthoz meghívott",
                "meetings_count": len(mts),
                "mentions_count": body_guest_mentions[gname],
                "hours_est": round(len(mts) * 0.75, 1),
            }
        )

    with (ELEMZES_DIR / "stat_4b_nem_kormanytagok.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(non_min_rows[0].keys()))
        w.writeheader()
        w.writerows(non_min_rows)

    # 4C: Ülésenkénti és éves bérköltség
    with (ELEMZES_DIR / "stat_4c_ules_koltseg.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(meeting_cost_rows[0].keys()))
        w.writeheader()
        w.writerows(meeting_cost_rows)

    yearly_cost_rows = []
    for yr in (2010, 2011, 2012):
        ym = [r for r in meeting_cost_rows if r["year"] == yr]
        tot_hrs = sum(r["duration_hours"] for r in ym)
        meas_cnt = sum(1 for r in ym if r["measured_duration"])
        min_gov = sum(r["ministers_gov_gross_huf"] for r in ym)
        min_tot = sum(r["ministers_total_gross_huf"] for r in ym)
        min_emp = sum(r["ministers_employer_huf"] for r in ym)
        all_gov = sum(r["all_gov_gross_huf"] for r in ym)
        all_tot = sum(r["all_total_gross_huf"] for r in ym)
        all_emp = sum(r["all_employer_huf"] for r in ym)
        all_26 = sum(r["counterfactual_2026_employer_huf"] for r in ym)
        ksh_m = rem_by_year[yr]["ksh_brutto_atlagkereset"]
        yearly_cost_rows.append(
            {
                "year": yr,
                "meetings_count": len(ym),
                "measured_meetings": meas_cnt,
                "total_hours": round(tot_hrs, 1),
                "avg_hours_per_meeting": round(tot_hrs / len(ym), 2),
                "ministers_gov_gross_huf": min_gov,
                "ministers_total_gross_huf": min_tot,
                "ministers_employer_huf": min_emp,
                "all_gov_gross_huf": all_gov,
                "all_total_gross_huf": all_tot,
                "all_employer_huf": all_emp,
                "counterfactual_2026_employer_huf": all_26,
                "avg_meeting_employer_huf": round(all_emp / len(ym)),
                "ksh_avg_gross_monthly_huf": ksh_m,
                "equiv_avg_worker_years": round(all_tot / (ksh_m * 12), 1),
            }
        )

    with (ELEMZES_DIR / "stat_4c_eves_koltseg.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(yearly_cost_rows[0].keys()))
        w.writeheader()
        w.writerows(yearly_cost_rows)

    # 4D: Visszatérő ügyek, tárca-eredményesség, hét napjai
    RECURRING_ISSUES = [
        ("Igazságügy, bíróságok, új Ptk. és új Btk.", r"polgari\s+torvenykonyv|bunteto\s+torvenykonyv|birosag|ugyeszseg|vegrehajtas"),
        ("Állami költségvetés és zárszámadás", r"koltsegvetes|zarszamadas"),
        ("Kormányhivatalok, járások és Magyary Program", r"kormanyhivatal|jaras|magyary|kormanyablak|teruleti\s+kozigazgatas"),
        ("Adótörvények, NAV és ágazati különadók", r"\bado[kzrsmt]|\badot|\bszja\b|\bafa\b|kulonado|bankado|jarulek|\bnav\b|adozas"),
        ("Önkormányzati átalakítás és adósságkonszolidáció", r"onkormanyzat|megyei\s+intezmeny|konszolidacio"),
        ("Felsőoktatási keretszámok és egyetemek (NKE/Ludovika)", r"felsooktatas|egyetem|foiskola|hallgato|osztondij|ludovika"),
        ("Rendkívüli kormányzati tartalék átcsoportosításai", r"rendkivuli\s+kormanyzati\s+intezkedes|eloiranyzat[\s\-]*atcsoportositas"),
        ("MÁV, Volán, BKV és közösségi közlekedés", r"\bmav\b|vasut|\bbkv\b|\bvolan\b|kozossegi\s+kozlekedes|szemelyszallitas"),
        ("Kórházak államosítása, gyógyszerkassza és Semmelweis Terv", r"egeszsegugy|korhaz|gyogyszer|betegellatas|mentoszolgalat|semmelweis\s+terv"),
        ("Nyugdíjrendszer és magánnyugdíjpénztárak", r"magannyugdij|nyugdij"),
        ("Energetika, Paks, földgáz és MOL-részvénycsomag", r"\bpaks|atomeromu|energi|foldgaz|\bmol\b|villamos\s+energia"),
        ("Új Széchenyi Terv és uniós operatív programok", r"szechenyi\s+terv|operativ\s+program|kiemelt\s+projekt|unios\s+forras|tamogatasi\s+szerzodes"),
        ("Árvízi, belvízi védekezés és vörösiszap-katasztrófa", r"arviz|belviz|vorosiszap|veszelyhelyzet|kolontar|devecser|\bmal\s+zrt"),
        ("Közalapítványok átvilágítása és megszüntetése", r"kozalapitvany"),
        ("Új Munka Törvénykönyve és közfoglalkoztatás", r"munka\s+torvenykonyv|kozfoglalkoztat"),
        ("Stadionok, sport és kiemelt budapesti beruházások", r"stadion|sportletesitmeny|olimpia|kossuth\s+ter|varnegyed|operahaz|muzeumi\s+negyed|vigado"),
        ("Köznevelés, pedagógusok és KLIK (iskolaállamosítás)", r"kozneveles|kozoktatas|klebelsberg|pedagogus|tankonyv|nemzeti\s+alaptanterv"),
        ("Devizahitelek, végtörlesztés és Nemzeti Eszközkezelő", r"devizahitel|vegtorlesztes|eszkozkezelo|arfolyamgat"),
        ("Malév Magyar Légiközlekedési Zrt. mentése és leállása", r"\bmalev\b"),
    ]

    cached_blocks = []
    for idx, m in enumerate(full_meetings, 1):
        rb = split_into_agenda_blocks(m)
        cached_blocks.append((idx, [norm(b) for b in rb], rb))

    rec_rows = []
    for label, pat in RECURRING_ISSUES:
        pts = 0
        mts = set()
        for idx, nblocks, _ in cached_blocks:
            for nb in nblocks:
                if re.search(pat, nb[:480]):
                    pts += 1
                    mts.add(idx)
        rec_rows.append({"issue": label, "agenda_items": pts, "meetings_count": len(mts)})
    rec_rows.sort(key=lambda r: -r["agenda_items"])

    with (ELEMZES_DIR / "stat_4d_visszatero_ugyek.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["issue", "agenda_items", "meetings_count"])
        w.writeheader()
        w.writerows(rec_rows)

    ROLE_LABELS = {
        "ROLE_KIM": "KIM (Közigazgatás és Igazságügy)",
        "ROLE_NGM": "NGM (Nemzetgazdaság)",
        "ROLE_NFM": "NFM (Nemzeti Fejlesztés)",
        "ROLE_EROF": "NEFMI / EMMI (Erőforrások)",
        "ROLE_BM": "BM (Belügy)",
        "ROLE_VM": "VM (Vidékfejlesztés)",
        "ROLE_KUM": "KÜM (Külügy)",
        "ROLE_HM": "HM (Honvédelem)",
    }
    min_dec = {k: Counter() for k in ROLE_LABELS}
    for _, _, raw_blocks in cached_blocks:
        for b in raw_blocks:
            d = classify_decision(b)
            for r in extract_block_roles(b):
                if r in min_dec:
                    min_dec[r][d] += 1

    eff_rows = []
    for r_key, r_lbl in ROLE_LABELS.items():
        c = min_dec[r_key]
        tot = sum(c.values())
        accepted = (
            c["Módosítás nélkül elfogadta"]
            + c["Módosítással / feltétellel fogadta el"]
            + c["Két ülés között kiadható (utóegyeztetéssel)"]
        )
        discussed = c["Megvitatta / tudomásul vette"]
        dropped = c["Levette / elnapolta / nem fogadta el"]
        eff_rows.append(
            {
                "ministry": r_lbl,
                "total_items": tot,
                "accepted_count": accepted,
                "discussed_count": discussed,
                "dropped_count": dropped,
                "accepted_pct": round(100.0 * accepted / max(1, tot), 1),
                "discussed_pct": round(100.0 * discussed / max(1, tot), 1),
                "dropped_pct": round(100.0 * dropped / max(1, tot), 1),
            }
        )
    eff_rows.sort(key=lambda r: -r["dropped_pct"])

    with (ELEMZES_DIR / "stat_4d_tarca_eredmenyesseg.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(eff_rows[0].keys()))
        w.writeheader()
        w.writerows(eff_rows)

    dow_names = ["Hétfő", "Kedd", "Szerda", "Csütörtök", "Péntek", "Szombat", "Vasárnap"]
    dow_cnt = Counter()
    for m in full_meetings:
        dow_cnt[dow_names[datetime.date.fromisoformat(m["start_date"]).weekday()]] += 1
    dow_rows = [
        {"day_name": d, "day_order": i + 1, "is_weekend": i >= 5, "meetings_count": dow_cnt[d]}
        for i, d in enumerate(dow_names)
    ]
    with (ELEMZES_DIR / "stat_4d_het_napjai.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(dow_rows[0].keys()))
        w.writeheader()
        w.writerows(dow_rows)

    meas_meetings = [r for r in meeting_cost_rows if r["measured_duration"]]
    meas_single = [r for r in meas_meetings if not r["is_multi_day"]]
    longest_overall = max(meas_meetings, key=lambda r: r["duration_minutes"])
    longest_single = max(meas_single, key=lambda r: r["duration_minutes"])
    shortest_overall = min(meas_meetings, key=lambda r: r["duration_minutes"])
    most_topics_m = max(meeting_cost_rows, key=lambda r: r["topics_count"])
    most_absent_m = max(meeting_cost_rows, key=lambda r: r["ministers_absent"])
    costliest_m = max(meeting_cost_rows, key=lambda r: r["all_employer_huf"])

    summary_payload = {
        "longest_overall": longest_overall,
        "longest_single_day": longest_single,
        "shortest_overall": shortest_overall,
        "most_topics_meeting": most_topics_m,
        "most_absent_meeting": most_absent_m,
        "costliest_meeting": costliest_m,
        "yearly_costs": yearly_cost_rows,
        "total_hours_all_years": round(sum(r["total_hours"] for r in yearly_cost_rows), 1),
        "total_gov_gross_huf": sum(r["all_gov_gross_huf"] for r in yearly_cost_rows),
        "total_with_mp_gross_huf": sum(r["all_total_gross_huf"] for r in yearly_cost_rows),
        "total_employer_cost_huf": sum(r["all_employer_huf"] for r in yearly_cost_rows),
        "total_2026_counterfactual_employer_huf": sum(r["counterfactual_2026_employer_huf"] for r in yearly_cost_rows),
        "total_ministers_employer_cost_huf": sum(r["ministers_employer_huf"] for r in yearly_cost_rows),
        "total_substitutions_events": len(substitution_events),
    }
    (DOCS_DATA_DIR / "extremes_summary.json").write_text(
        json.dumps(summary_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("=== EXTREMITÁSOK ÉS KÖLTSÉGEK ÖSSZEFOGLALÓ (v2 JSON alapján) ===")
    print(f"Mért időtartamú ülések: {len(meas_meetings)}/126")
    print(f"Leghosszabb ülés (összesen): #{longest_overall['meeting_index']} ({longest_overall['date_label']}) -> {format_hm(longest_overall['duration_hours'])}, {longest_overall['topics_count']} téma")
    print(f"Leghosszabb egynapos ülés:   #{longest_single['meeting_index']} ({longest_single['date_label']}) -> {format_hm(longest_single['duration_hours'])} ({longest_single['start_clock']}–{longest_single['end_clock']})")
    print(f"Legrövidebb ülés:            #{shortest_overall['meeting_index']} ({shortest_overall['date_label']}) -> {format_hm(shortest_overall['duration_hours'])} ({shortest_overall['start_clock']}–{shortest_overall['end_clock']})")
    print(f"Legtöbb egyszerre hiányzó miniszter: #{most_absent_m['meeting_index']} ({most_absent_m['date_label']}) -> {most_absent_m['ministers_absent']} távol / {most_absent_m['ministers_present']} jelen")

    print("\n--- Kormánytagok jelenléte, ülésezési órái és bérköltsége ---")
    for r in sorted(min_rows, key=lambda x: (-x["attendance_pct"], -x["present_total"])):
        mp_tag = "+OGY" if r["is_mp"] else "külsős"
        print(f"  {r['short_label']:52s} [{mp_tag:6s}] | Jelen: {r['present_total']:3d}/{r['active_meetings']:3d} ({r['attendance_pct']:5.1f}%, rész: {r['present_partial']:2d}) | Távol: {r['absent_total']:2d} (hely: {r['absent_substituted']:2d}) | {r['hours_total_est']:5.1f} h | Munkáltatói: {r['total_employer_huf']/1e6:5.2f} M Ft (csak korm.bruttó: {r['gov_only_gross_huf']/1e6:4.2f} M)")

    print("\n--- Top 14 helyettesítő pár ---")
    for r in sub_mat_rows[:14]:
        print(f"  {r['minister_label']:50s} <- {r['substitute_name']:22s}: {r['total_substitutions']:2d}x (teljes: {r['full_substitutions']}, részidős: {r['partial_substitutions']})")

    print("\n--- Éves adófizetői bérköltség ---")
    for y in yearly_cost_rows:
        print(f"  {y['year']}: {y['meetings_count']} ülés, {y['total_hours']} h | Kormánytagok munkáltatói: {y['ministers_employer_huf']/1e6:.2f} M Ft | Teljes ülésterem munkáltatói: {y['all_employer_huf']/1e6:.2f} M Ft (csak korm.illetmény bruttó: {y['all_gov_gross_huf']/1e6:.2f} M Ft; átlag/ülés: {y['avg_meeting_employer_huf']:,} Ft; ~{y['equiv_avg_worker_years']} átlagbér-év) | 2026-os bérrel: {y['counterfactual_2026_employer_huf']/1e6:.2f} M Ft")
    print(f"  ÖSSZESEN (2010–2012): {summary_payload['total_hours_all_years']} h | Tisztán korm. bruttó: {summary_payload['total_gov_gross_huf']/1e6:.2f} M Ft | Képviselői alapdíjjal bruttó: {summary_payload['total_with_mp_gross_huf']/1e6:.2f} M Ft | Teljes munkáltatói (+27% TB/szocho): {summary_payload['total_employer_cost_huf']/1e6:.2f} M Ft | 2026-os bérszinten: {summary_payload['total_2026_counterfactual_employer_huf']/1e6:.2f} M Ft")


if __name__ == "__main__":
    main()
