#!/usr/bin/env python3
"""
Kinyeri a v2 (nagy felbontású + AI-lektorált) kormányülési korpuszból a három új entitás- és térinformatikai adatbázist:

  1. 7A – 'Ki kicsoda' prozopográfiai adattár (minden említett valós személy, tisztségével és szerepkörével):
       -> elemzes/stat_7a_ki_kicsoda.csv
       -> docs/data/who_is_who.json

  2. 7B – Magyarországi földrajzi nevek (települések és megyék GPS-koordinátákkal a hőtérképhez):
       -> elemzes/stat_7b_magyar_telepulesek.csv
       -> elemzes/stat_7b_megyek_osszesito.csv
       -> docs/data/hungary_places.json

  3. 7C – Magyarországon kívül említett külföldi országok teljes listája:
       -> elemzes/stat_7c_kulfoldi_orszagok.csv
       -> docs/data/foreign_countries.json
"""

from __future__ import annotations

import csv
import gzip
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_DIR / "data"
ELEMZES_DIR = REPO_DIR / "elemzes"
DOCS_DATA_DIR = REPO_DIR / "docs" / "data"

CORPUS_V2_GZ = DATA_DIR / "kormanyulesek_2010_2012_ai_javitott_v2.json.gz"
COUNTIES_GEOJSON = DATA_DIR / "hungary_counties_gadm41.geojson"
SETTLEMENTS_GAZETTEER_GZ = DATA_DIR / "hungary_settlements_gazetteer.json.gz"


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


# ==============================================================================
# 1. KI KICSODA PROZOPOGRÁFIAI KATALÓGUS (KORTÁRS SZEREPLŐK PONTOS TISZTSÉGGEL)
# (A történelmi intézmény-/programnévadók – Széll Kálmán, Klebelsberg Kunó, Magyary Zoltán,
#  Baross Gábor, Darányi Ignác, Puskás Ferenc, Liszt Ferenc stb. – külön szűrve, hogy a
#  táblázat 100%-ban valódi politikai, közigazgatási, gazdasági és közéleti szereplőket tartalmazzon.)
# ==============================================================================
PROSOPOGRAPHY: list[tuple[str, str, str, str, str, str]] = [
    # (Név, Kategória, Tisztség 2010–2012, Intézmény/Tárca, Kereső-regex, Jellemző kontextus)
    # --- 1. Kormánytagok ---
    ("Orbán Viktor", "Kormánytag", "miniszterelnök", "Miniszterelnökség (ME)", r"\bOrbán\s+Viktor\w*", "Mind a 126 kormányülés elnöke; stratégiai és napirend előtti irányítás"),
    ("Semjén Zsolt", "Kormánytag", "miniszterelnök-helyettes, nemzetpolitikáért felelős tárca nélküli miniszter", "Miniszterelnökség / MEH", r"\bSemjén\s+Zsolt\w*", "Általános miniszterelnök-helyettes, kettős állampolgárság, egyházügyek"),
    ("Navracsics Tibor", "Kormánytag", "miniszterelnök-helyettes, közigazgatási és igazságügyi miniszter", "KIM", r"\bNavracsics\s+Tibor\w*", "Legaktívabb előterjesztő: Alaptörvény, kormányhivatalok, járások, Ptk./Btk."),
    ("Pintér Sándor", "Kormánytag", "belügyminiszter", "BM", r"\bPintér\s+Sándor\w*", "Közbiztonság, katasztrófavédelem (árvíz, vörösiszap), önkormányzatok, közmunka"),
    ("Matolcsy György", "Kormánytag", "nemzetgazdasági miniszter", "NGM", r"\bMatolcsy\s+György\w*", "Költségvetés, egykulcsos SZJA, különadók, Széll Kálmán Terv, magánnyugdíjpénztárak"),
    ("Fellegi Tamás", "Kormánytag", "nemzeti fejlesztési miniszter (2010–2011), majd IMF-tárgyalásokért felelős tárca nélküli miniszter (2011–2012)", "NFM / TNM", r"\bFellegi\s+Tamás\w*", "Állami vagyon, energetika, közlekedés (MÁV, Malév), majd IMF/EU-tárgyalások"),
    ("Németh Lászlóné", "Kormánytag", "nemzeti fejlesztési miniszter (2011. dec. – 2012)", "NFM", r"\bNémeth\s+Lászlóné\w*", "Állami vagyongazdálkodás, rezpiaci/energetikai ügyek (MVM–E.ON), közlekedés"),
    ("Réthelyi Miklós", "Kormánytag", "nemzeti erőforrás miniszter (2010–2012. máj.)", "NEFMI", r"\bRéthelyi\s+Miklós\w*", "Köznevelési és felsőoktatási törvény, egészségügyi struktúraátalakítás, kultúra"),
    ("Balog Zoltán", "Kormánytag", "társadalmi felzárkózásért felelős államtitkár (KIM, 2010–2012), majd az emberi erőforrások minisztere (2012. máj.–)", "KIM / EMMI", r"\bBalog\s+Zoltán\w*", "Roma integráció és felzárkózás, majd 2012 májusától az EMMI vezetője (KLIK, kórházátvétel)"),
    ("Fazekas Sándor", "Kormánytag", "vidékfejlesztési miniszter", "VM", r"\bFazekas\s+Sándor\w*", "Nemzeti Földalap, Darányi Ignác Terv, élelmiszerlánc-biztonság, vörösiszap-kármentesítés"),
    ("Martonyi János", "Kormánytag", "külügyminiszter", "KÜM", r"\bMartonyi\s+János\w*", "2011-es magyar EU-elnökség, kétoldalú egyezmények, keleti nyitás, nemzetközi viták"),
    ("Hende Csaba", "Kormánytag", "honvédelmi miniszter", "HM", r"\bHende\s+Csaba\w*", "Honvédségi reform, önkéntes tartalékos rendszer, ISAF-misszió, katasztrófavédelmi közreműködés"),
    ("Varga Mihály", "Kormánytag", "Miniszterelnökséget vezető államtitkár (2010–2012. jún.), majd nemzetközi pénzügyi szervezetekért felelős tárca nélküli miniszter", "ME / TNM", r"\bVarga\s+Mihály\w*", "104 ülésen a Miniszterelnökség vezetője, 2012 nyarától az IMF/EU-tárgyalások minisztere"),
    # --- 2. Államtitkárok, helyettes államtitkárok és kormányszóvivők ---
    ("Lázár János", "Államtitkár / szóvivő", "Fidesz-frakcióvezető (2010–2012), majd Miniszterelnökséget vezető államtitkár (2012. jún.–)", "OGY / Miniszterelnökség", r"\bLázár\s+János\w*", "Parlamenti törvényalkotási egyeztetések, majd 2012 júniusától a Miniszterelnökség vezetője"),
    ("Gál András Levente", "Államtitkár / szóvivő", "közigazgatási államtitkár (KIM), majd a Jó Állam fejlesztéséért felelős kormánybiztos", "KIM", r"\bGál\s+András(?:\s+Levente)?\w*", "A közigazgatási államtitkári értekezletek és kormányülési előkészítés kulcsszereplője"),
    ("Biró Marcel", "Államtitkár / szóvivő", "közigazgatási államtitkár (KIM, 2011 végétől)", "KIM", r"\bB[ií]ró\s+Marcell?\w*", "A KIM közigazgatási államtitkáraként állandó kormányülési résztvevő 2011 végétől"),
    ("Nagy Anna", "Államtitkár / szóvivő", "kormányszóvivő (2010–2011)", "Miniszterelnökség / KIM", r"\bNagy\s+Ann[aá]\w*", "A második Orbán-kormány első kormányszóvivője (2010–2011)"),
    ("Giró-Szász András", "Államtitkár / szóvivő", "kormányszóvivő (2011. szept. – 2012)", "Miniszterelnökség", r"\bGiró-Szász\s+András\w*", "Kormányszóvivő 2011 őszétől, rendszeres címlapi állandó meghívott"),
    ("Szijjártó Péter", "Államtitkár / szóvivő", "a miniszterelnök szóvivője (2010–2012), majd külügyi és külgazdasági államtitkár (2012. jún.–)", "Miniszterelnökség / ME", r"\bSzijjártó\s+Péter\w*", "Miniszterelnöki szóvivő, 2012 nyarától a keleti nyitásért és külgazdaságért felelős államtitkár"),
    ("Németh Zsolt", "Államtitkár / szóvivő", "parlamenti államtitkár", "KÜM", r"\bNémeth\s+Zsolt\w*", "A leggyakoribb miniszterhelyettesítő a kabinetben (Martonyi Jánost 29 ülésen pótolta)"),
    ("Győri Enikő", "Államtitkár / szóvivő", "EU-ügyekért felelős államtitkár", "KÜM", r"\bGyőri\s+Enikő\w*", "A 2011-es magyar EU-elnökség operatív felelőse; 17 ülésen helyettesítette a külügyminisztert"),
    ("Cséfalvay Zoltán", "Államtitkár / szóvivő", "stratégiáért felelős / parlamenti és gazdaságstratégiáért felelős államtitkár", "NGM", r"\bCséfalvay\s+Zoltán\w*", "Matolcsy György első számú helyettese (22 kormányülésen); Új Széchenyi Terv és versenyképesség"),
    ("Naszvadi György", "Államtitkár / szóvivő", "államháztartásért felelős államtitkár", "NGM", r"\bNaszvadi\s+György\w*", "Az éves költségvetések, hiánycélok és tartalék-átcsoportosítások szakmai felelőse"),
    ("Kármán András", "Államtitkár / szóvivő", "adó- és pénzügyi szabályozásért felelős államtitkár (2010–2011)", "NGM", r"\bKármán\s+András\w*", "Devizahiteles konstrukciók (árfolyamgát), adórendszer és banki tárgyalások"),
    ("Pleschinger Gyula", "Államtitkár / szóvivő", "adó- és pénzügyekért felelős államtitkár (2011–2012)", "NGM", r"\b(?:Pleschinger|Piusokinger)\s+Gyul[aá]\w*", "IMF/EU-egyeztetések és a 2012–2013-as adó- és pénzügyi szabályozás államtitkára"),
    ("Tállai András", "Államtitkár / szóvivő", "önkormányzati államtitkár", "BM", r"\bTállai\s+András\w*", "Új önkormányzati törvény és az önkormányzati adósságkonszolidáció előkészítője"),
    ("Kontrát Károly", "Államtitkár / szóvivő", "parlamenti államtitkár", "BM", r"\bKontrát\s+Károly\w*", "Pintér Sándor állandó parlamenti helyettese (12 ülésen pótolta a belügyminisztert)"),
    ("Rétvári Bence", "Államtitkár / szóvivő", "parlamenti államtitkár", "KIM", r"\bRétvári\s+Benc[eé]\w*", "Közszolgálati életpálya, kormányablakok és parlamenti képviselet; 11 ülésen helyettesített"),
    ("Répássy Róbert", "Államtitkár / szóvivő", "igazságügyért felelős államtitkár", "KIM", r"\bRépássy\s+Róbert\w*", "Bírósági reform, Btk./Ptk. kodifikáció és igazságügyi előterjesztések"),
    ("Kovács Zoltán", "Államtitkár / szóvivő", "kormányzati kommunikációért, majd társadalmi kapcsolatokért felelős államtitkár", "KIM / EMMI", r"\bKovács\s+Zoltán\w*", "EU-elnökségi és nemzetközi kormányzati kommunikáció, állami ünnepek"),
    ("Fónagy János", "Államtitkár / szóvivő", "parlamenti államtitkár", "NFM", r"\bFónagy\s+János\w*", "Nemzeti fejlesztési, közlekedési és állami vagyonügyek parlamenti államtitkára (21 ülésen)"),
    ("Völner Pál", "Államtitkár / szóvivő", "infrastruktúráért felelős államtitkár", "NFM", r"\bVölner\s+Pál\w*", "Közlekedési nagyprojektek, MÁV/BKV/autópálya-fejlesztések és energetika"),
    ("Bencsik János", "Államtitkár / szóvivő", "energetikáért és otthonteremtésért felelős államtitkár (2010–2011), majd miniszterelnöki megbízott", "NFM / ME", r"\bBencsik\s+János\w*", "Energiastratégia és klímapolitika, később határon túli gazdasági ügyek"),
    ("Nyitrai Zsolt", "Államtitkár / szóvivő", "infokommunikációért felelős államtitkár (2010–2011)", "NFM", r"\bNyitrai\s+Zsolt\w*", "Digitális megújulás, frekvenciagazdálkodás és e-közigazgatás"),
    ("Hegmanné Nemes Sára", "Államtitkár / szóvivő", "vagyonpolitikáért felelős államtitkár", "NFM", r"\bHegmanné\s+Nemes\s+Sár[aá]\w*", "Állami vagyongazdálkodás és társasági portfólió"),
    ("Halász János", "Államtitkár / szóvivő", "parlamenti államtitkár", "NEFMI / EMMI", r"\bHalász\s+János\w*", "Réthelyi Miklós és Balog Zoltán parlamenti államtitkára (19 ülésen helyettesített)"),
    ("Hoffmann Rózsa", "Államtitkár / szóvivő", "oktatásért / köznevelésért felelős államtitkár", "NEFMI / EMMI", r"\bHoffmann\s+Rózs[aá]\w*", "A köznevelési törvény, a pedagógus-életpálya és a felsőoktatási átalakítás előkészítője"),
    ("Szócska Miklós", "Államtitkár / szóvivő", "egészségügyért felelős államtitkár", "NEFMI / EMMI", r"\bSzócska\s+Miklós\w*", "Semmelweis Terv, kórházak állami átvétele (GYEMSZI), népegészségügyi adó"),
    ("Soltész Miklós", "Államtitkár / szóvivő", "szociális, család- és ifjúságügyért felelős államtitkár", "NEFMI / EMMI", r"\bSoltész\s+Miklós\w*", "Családtámogatási rendszer, gyermekvédelem, megváltozott munkaképességűek ellátása"),
    ("Czomba Sándor", "Államtitkár / szóvivő", "foglalkoztatáspolitikáért felelős államtitkár", "NGM", r"\bCzomba\s+Sándor\w*", "Új Munka Törvénykönyve, szakképzési átalakítás és munkahelyvédelmi akcióterv"),
    ("Ángyán József", "Államtitkár / szóvivő", "parlamenti államtitkár (2010–2012. jan.)", "VM", r"\bÁngyán\s+József\w*", "Vidékstratégia és földbirtok-politika; 9 ülésen helyettesítette Fazekas Sándort"),
    ("Budai Gyula", "Államtitkár / szóvivő", "elszámoltatási kormánybiztos (2010–2012), majd a VM parlamenti államtitkára (2012–)", "ME / VM", r"\bBudai\s+Gyul[aá]\w*", "Állami vagyonvesztéses ügyek kormánybiztosa, majd 2012 tavaszától VM parlamenti államtitkár"),
    ("Czerván György", "Államtitkár / szóvivő", "agrár-gazdaságért felelős államtitkár", "VM", r"\bCzerván\s+György\w*", "EU Közös Agrárpolitika (KAP), agrártámogatások és piaci intézkedések"),
    ("Kardeván Endre", "Államtitkár / szóvivő", "élelmiszerlánc-felügyeletért és agrár-szakigazgatásért felelős államtitkár", "VM", r"\bKardeván\s+Endr[eé]\w*", "Élelmiszer-biztonság (NÉBIH létrehozása) és állategészségügy"),
    ("Illés Zoltán", "Államtitkár / szóvivő", "környezetügyért felelős államtitkár", "VM", r"\bIllés\s+Zoltán\w*", "Vörösiszap-katasztrófa kármentesítése, hulladékgazdálkodási törvény, Natura 2000"),
    ("Simicskó István", "Államtitkár / szóvivő", "parlamenti államtitkár (HM), majd sportért felelős államtitkár (EMMI, 2012 őszétől)", "HM / EMMI", r"\bSimicskó\s+István\w*", "Honvédelmi törvényjavaslatok (13 ülésen HM-helyettes), majd sportállamtitkár"),
    ("Molnár Ágnes", "Államtitkár / szóvivő", "fejlesztéspolitikai koordinációért felelős államtitkár (2010–2011)", "NFM", r"\bMolnár\s+Ágnes\w*", "Uniós fejlesztési források és operatív programok koordinációja"),
    ("Szászfalvi László", "Államtitkár / szóvivő", "egyházi, nemzetiségi és civil társadalmi kapcsolatokért felelős államtitkár (2010–2012)", "KIM", r"\bSzászfalvi\s+László\w*", "Egyházügyi törvény, nemzetiségi önkormányzatok és civil alap (NEA)"),
    ("Halasi Tibor", "Államtitkár / szóvivő", "közigazgatási államtitkár", "Miniszterelnökség", r"\bHalasi\s+Tibor\w*", "A Miniszterelnökség hivatali és jogi koordinációja"),
    ("Balog Ádám", "Államtitkár / szóvivő", "adóügyekért felelős helyettes államtitkár", "NGM", r"\bBalog\s+Ádám\w*", "Adópolitikai előterjesztések napirendi meghívottja (2011–2012)"),
    ("Kumin Ferenc", "Államtitkár / szóvivő", "nemzetközi kommunikációért felelős helyettes államtitkár", "Miniszterelnökség", r"\bKumin\s+Ferenc\w*", "Nemzetközi sajtókapcsolatok és külföldi kormányzati kommunikáció (2012)"),
    # --- 3. Kormánybiztosok, miniszterelnöki és miniszteri biztosok / főtanácsadók ---
    ("Bakondi György", "Kormánybiztos / biztos", "katasztrófavédelmi főigazgató, vörösiszap-újjáépítési kormánybiztos", "BM / OKF", r"\bBakondi\s+György\w*", "A kolontári/devecseri vörösiszap-katasztrófa védekezési és újjáépítési kormánybiztosa"),
    ("Barsiné Pataki Etelka", "Kormánybiztos / biztos", "az EU Duna Régió Stratégiáért felelős kormánybiztos", "KÜM", r"\bBarsiné\s+Pataki\s+Etelk[aá]\w*", "A 2011-es magyar EU-elnökség kiemelt Duna-stratégiájának kormánybiztosa"),
    ("Fürjes Balázs", "Kormánybiztos / biztos", "kiemelt budapesti beruházásokért felelős kormánybiztos", "Miniszterelnökség / NFM", r"\bFürjes\s+Balázs\w*", "Új Puskás Stadion, Tüskecsarnok, Dagály és kiemelt fővárosi fejlesztések"),
    ("Baán László", "Kormánybiztos / biztos", "az új nemzeti közgyűjteményi épületegyüttesért (Múzeumi Negyed) felelős kormánybiztos", "NEFMI / EMMI", r"\bBaán\s+László\w*", "A Szépművészeti Múzeum főigazgatója, a Városligeti Múzeumi Negyed koncepciójának előterjesztője"),
    ("Ókovács Szilveszter", "Kormánybiztos / biztos", "a Magyar Állami Operaház kormánybiztosa", "NEFMI / EMMI", r"\bÓkovács\s+Szilveszter\w*", "Az Operaház és az Erkel Színház megújításáért felelős kormánybiztos"),
    ("Vígh László", "Kormánybiztos / biztos", "sportlétesítmény-fejlesztésért felelős kormánybiztos", "NEFMI / NFM", r"\bVígh\s+László\w*", "A Puskás Ferenc Stadion és kiemelt sportlétesítmények előkészítése"),
    ("Zumbok Ferenc", "Kormánybiztos / biztos", "a budai Várnegyed és a Várkert Bazár megújításáért felelős kormánybiztos", "KIM / ME", r"\bZumbok\s+Ferenc\w*", "A Várkert Bazár és a budai Várnegyed rekonstrukciója"),
    ("Papcsák Ferenc", "Kormánybiztos / biztos", "elszámoltatási és korrupcióellenes kormánybiztos (2010), zuglói polgármester, OGY-képviselő", "ME / OGY", r"\bPapcsák\s+Ferenc\w*", "2010 nyarán elszámoltatási kormánybiztosi előterjesztések"),
    ("Robák Ferenc", "Kormánybiztos / biztos", "az EU-elnökség operatív előkészítéséért és lebonyolításáért felelős kormánybiztos", "KÜM", r"\bRobák\s+Ferenc\w*", "A 2011. első félévi magyar EU-elnökség logisztikai és szervezési kormánybiztosa"),
    ("Balsai István", "Kormánybiztos / biztos", "miniszterelnöki megbízott (2006. őszi események vizsgálata), majd alkotmánybíró", "ME / OGY", r"\bBalsai\s+István\w*", "Jelentés a 2006. őszi tömegoszlatások vizsgálatáról"),
    ("Selmeczi Gabriella", "Kormánybiztos / biztos", "nyugdíjvédelmi miniszterelnöki megbízott, Fidesz-szóvivő", "ME / OGY", r"\bSelmeczi\s+Gabriell[aá]\w*", "A magánnyugdíjpénztári tagok állami nyugdíjrendszerbe való visszalépésének kommunikációja"),
    ("Farkas Flórián", "Kormánybiztos / biztos", "az Országos Roma Önkormányzat (ORÖ) elnöke, roma felzárkózási megbízott", "ORÖ / OGY", r"\bFarkas\s+Flórián\w*", "Híd a munka világába program és az ORÖ keretmegállapodásai"),
    ("Székely László", "Kormánybiztos / biztos", "az új Polgári Törvénykönyv kodifikációjáért felelős miniszteri biztos", "KIM", r"\bSzékely\s+László\w*", "Az új Ptk. koncepciójának és normaszövegének bemutatása a Kormány előtt"),
    ("Szabó Marcel", "Kormánybiztos / biztos", "határokkal osztott természeti erőforrásokért (Bős–Nagymaros) felelős miniszteri biztos", "KIM / KÜM", r"\bSzabó\s+Marcell?\w*", "A bős–nagymarosi vízlépcsőrendszerrel kapcsolatos nemzetközi jogi tárgyalások"),
    ("Becsey Zsolt", "Kormánybiztos / biztos", "külgazdasági államtitkár (2010–2011), majd miniszterelnöki főtanácsadó", "NGM / ME", r"\bBecsey\s+Zsolt\w*", "Nemzetközi gazdasági és pénzügyi tárgyalások"),
    ("Gottfried Péter", "Kormánybiztos / biztos", "a miniszterelnök európai uniós főtanácsadója", "Miniszterelnökség", r"\bGottfried\s+Péter\w*", "EU-s költségvetési keret (MFF), gazdasági kormányzás és tanácsadói testület"),
    ("Teplán István", "Kormánybiztos / biztos", "miniszteri biztos", "KIM / NFM", r"\bTeplán\s+István\w*", "Miniszteri biztosi kinevezés a kormányülés napirendjén"),
    ("Baranyai Gábor", "Kormánybiztos / biztos", "miniszteri biztos / EU-szakdiplomata", "KÜM / NFM", r"\bBaranyai\s+Gábor\w*", "Miniszteri biztosi kinevezés és uniós környezet-/energiapolitika"),
    ("Szabó Csaba", "Kormánybiztos / biztos", "miniszteri biztos (Magyar Nemzeti Levéltár előkészítése)", "KIM / VM", r"\bSzabó\s+Csab[aá]\w*", "Miniszteri biztosi javaslat"),
    ("Tiffán Zsolt", "Kormánybiztos / biztos", "országgyűlési képviselő, az Ős-Dráva Program kormánybiztosa", "OGY / VM", r"\b(?:Tiffán|Titfán)\s+Zsolt\w*", "Baranya/Ormánság térségfejlesztése napirendi meghívottként"),
    ("Andrew G. Vajna", "Kormánybiztos / biztos", "a magyar filmipar megújításáért felelős kormánybiztos", "NEFMI / EMMI", r"\b(?:Andrew\s+G\.\s+)?Vajn[aá]\w*", "A Magyar Nemzeti Filmalap létrehozása és a filmipari támogatási rendszer átalakítása"),
    # --- 4. Közjogi méltóságok és független / állami csúcsintézmények vezetői ---
    ("Schmitt Pál", "Közjogi méltóság / intézményvezető", "a Magyar Köztársaság / Magyarország köztársasági elnöke (2010–2012. ápr.)", "Köztársasági Elnöki Hivatal", r"\bSchmitt\s+Pál\w*", "2010. augusztus 11-én személyesen részt vett és felszólalt a kormányülésen"),
    ("Mádl Ferenc", "Közjogi méltóság / intézményvezető", "volt köztársasági elnök (2000–2005, elhunyt 2011. máj. 29.)", "KEH", r"\bMádl\s+Ferenc\w*", "Állami temetésének előkészítése (2011. június 7.) a kormányülés napirendjén"),
    ("Simor András", "Közjogi méltóság / intézményvezető", "a Magyar Nemzeti Bank (MNB) elnöke", "MNB", r"\bSimor\s+András\w*", "Devizahiteles csomag és pénzügyi stabilitási napirendi pontok meghívottja"),
    ("Polt Péter", "Közjogi méltóság / intézményvezető", "legfőbb ügyész", "Legfőbb Ügyészség", r"\bPolt\s+Péter\w*", "Büntetőjogi és ügyészségi törvényjavaslatok napirendi meghívottja"),
    ("Pálinkás József", "Közjogi méltóság / intézményvezető", "a Magyar Tudományos Akadémia (MTA) elnöke", "MTA", r"\bPálinkás\s+József\w*", "Nemzeti kutatás-fejlesztési, innovációs és akadémiai finanszírozási napirend meghívottja"),
    ("Domokos László", "Közjogi méltóság / intézményvezető", "az Állami Számvevőszék (ÁSZ) elnöke", "ÁSZ", r"\bDomokos\s+László\w*", "ÁSZ-törvény és közpénzügyi ellenőrzési ügyek"),
    ("Szász Károly", "Közjogi méltóság / intézményvezető", "a Pénzügyi Szervezetek Állami Felügyelete (PSZÁF) elnöke", "PSZÁF", r"\bSzász\s+Károly\w*", "Bankfelügyeleti, biztosítási és devizahiteles napirendi pontok meghívottja"),
    ("Szalai Annamária", "Közjogi méltóság / intézményvezető", "a Nemzeti Média- és Hírközlési Hatóság (NMHH) és a Médiatanács elnöke", "NMHH", r"\bSzalai\s+Annamári[aá]\w*", "Új médiatörvény, digitális átállás és frekvenciapályázatok"),
    ("Borkai Zsolt", "Közjogi méltóság / intézményvezető", "a Magyar Olimpiai Bizottság (MOB) elnöke, Győr polgármestere", "MOB / Győr", r"\bBorkai\s+Zsolt\w*", "2012-es londoni olimpiai felkészülés és sportfinanszírozási átalakítás"),
    ("Vékás Lajos", "Közjogi méltóság / intézményvezető", "a Polgári Jogi Kodifikációs Főbizottság elnöke, akadémikus", "MTA / KIM", r"\bVékás\s+Lajos\w*", "Az új Polgári Törvénykönyv (Ptk.) kormányülési tárgyalásának meghívottja"),
    ("Papp Károly", "Közjogi méltóság / intézményvezető", "rendőr dandártábornok (KEKKH / rendőrségi vezető)", "BM / ORFK", r"\bPapp\s+Károly\w*", "Nemzeti konzultáció és rendészeti feladatok végrehajtása"),
    ("Mészáros József", "Közjogi méltóság / intézményvezető", "az Országos Nyugdíjbiztosítási Főigazgatóság (ONYF) főigazgatója", "ONYF", r"\bMészáros\s+József\w*", "Nyugdíjrendszer átalakítása és a magánnyugdíjpénztári visszalépések lebonyolítása"),
    ("Bordás Gábor", "Közjogi méltóság / intézményvezető", "közigazgatási államtitkár / a Kormányzati Ellenőrzési Hivatal (KEHI) vezetője, FB-tag", "ME / KEHI", r"\bBordás\s+Gábor\w*", "Közalapítványi felügyelőbizottsági és kormányzati igazgatási feladatok"),
    # --- 5. Országgyűlési / EP-képviselők és önkormányzati vezetők ---
    ("Tarlós István", "Képviselő / önkormányzati vezető", "Budapest főpolgármestere", "Fővárosi Önkormányzat", r"\bTarlós\s+I(?:stván|ván)\w*", "BKV-finanszírozás, fővárosi közösségi közlekedés és önkormányzati egyeztetések"),
    ("Kósa Lajos", "Képviselő / önkormányzati vezető", "Debrecen polgármestere, a Fidesz ügyvezető alelnöke, OGY-képviselő", "Debrecen / OGY", r"\bKósa\s+Lajos\w*", "Önkormányzati finanszírozás, debreceni fejlesztések és törvényjavaslatok"),
    ("Rogán Antal", "Képviselő / önkormányzati vezető", "az OGY Gazdasági és Informatikai Bizottságának elnöke, majd Fidesz-frakcióvezető (2012. jún.–), V. ker. polgármester", "OGY / Fidesz", r"\bRogán\s+Antal\w*", "Gazdasági, banki és devizahiteles parlamenti indítványok, majd frakcióvezető"),
    ("Szájer József", "Képviselő / önkormányzati vezető", "európai parlamenti képviselő, az Alaptörvény Szövegezési Bizottságának vezetője", "EP / Fidesz", r"\bSzájer\s+József\w*", "EU-ügyek és az új Alaptörvény előkészítése"),
    ("Cser-Palkovics András", "Képviselő / önkormányzati vezető", "Székesfehérvár polgármestere, országgyűlési képviselő", "Székesfehérvár / OGY", r"\bCser-Palkovics\s+András\w*", "Önkormányzati és összeférhetetlenségi törvényjavaslatok"),
    ("Szalay Ferenc", "Képviselő / önkormányzati vezető", "Szolnok polgármestere, országgyűlési képviselő", "Szolnok / OGY", r"\bSzalay\s+Ferenc\w*", "Kuratóriumi tagság és térségi önkormányzati ügyek"),
    ("Kerényi János", "Képviselő / önkormányzati vezető", "országgyűlési képviselő (Fidesz)", "OGY", r"\bKerényi(?:\s+János)?\b", "Parlamenti módosító indítványok kormányzati véleményezése"),
    ("Márton Attila", "Képviselő / önkormányzati vezető", "országgyűlési képviselő (Fidesz)", "OGY", r"\bMárton\s+Attil[aá]\w*", "Költségvetési módosító indítvány véleményezése"),
    ("Lasztovicza Jenő", "Képviselő / önkormányzati vezető", "a Veszprém Megyei Közgyűlés elnöke, országgyűlési képviselő", "Veszprém megye / OGY", r"\bLasztovicza\s+Jenő\w*", "A vörösiszap-katasztrófa utáni rendkívüli kormányülések meghívottja"),
    ("Ékes József", "Képviselő / önkormányzati vezető", "Ajka térségi országgyűlési képviselő", "OGY", r"\bÉkes\s+József\w*", "Az ajkai/kolontári vörösiszap-katasztrófa helyszíni tapasztalatainak ismertetése"),
    ("Kocsis Máté", "Képviselő / önkormányzati vezető", "Budapest VIII. kerület (Józsefváros) polgármestere, OGY-képviselő", "Józsefváros / OGY", r"\bKocsis\s+Máté\w*", "Közép-Magyarországi Regionális Fejlesztési Tanács delegálás, Ludovika"),
    ("Pesti Imre", "Képviselő / önkormányzati vezető", "Budapest Főváros Kormányhivatalát vezető kormánymegbízott, OGY-képviselő", "BFKH / OGY", r"\bPesti\s+Imr[eé]\w*", "Fővárosi kormányhivatal felállítása és regionális fejlesztési tanács"),
    ("Vinnai Győző", "Képviselő / önkormányzati vezető", "Szabolcs-Szatmár-Bereg megyei kormánymegbízott, OGY-képviselő", "Kormányhivatal / OGY", r"\bVinnai\s+Győző\w*", "Megyei kormányhivatal és Észak-Alföldi Regionális Fejlesztési Tanács"),
    ("Kozma Péter", "Képviselő / önkormányzati vezető", " a Szabolcs-Szatmár-Bereg Megyei Közgyűlés alelnöke / kormánymegbízott, OGY-képviselő", "OGY", r"\bKozma\s+Péter\w*", "Regionális fejlesztési tanácsi tagság"),
    ("Bóka István", "Képviselő / önkormányzati vezető", "Balatonfüred polgármestere, országgyűlési képviselő", "Balatonfüred / OGY", r"\bBóka\s+István\w*", "Költségvetési és balatoni fejlesztési módosító indítványok"),
    ("Bánki Erik", "Képviselő / önkormányzati vezető", "az OGY Sport- és Turisztikai Bizottságának elnöke, majd EP-képviselő", "OGY / EP", r"\bBánki\s+Erik\w*", "Turisztikai és költségvetési módosító indítványok"),
    ("Kara Ákos", "Képviselő / önkormányzati vezető", "Győr térségi országgyűlési képviselő", "OGY", r"\bKara\s+Ákos\w*", "Önkormányzati és idegenforgalmi adóval kapcsolatos módosító javaslatok"),
    ("Gyopáros Alpár", "Képviselő / önkormányzati vezető", "Csornai országgyűlési képviselő", "OGY", r"\bGyopáros\s+Alpár\w*", "Önkormányzati idegenforgalmi adóval kapcsolatos módosító javaslatok"),
    ("Rubovszky György", "Képviselő / önkormányzati vezető", "az OGY Mentelmi Bizottságának elnöke (KDNP)", "OGY", r"\bRubovszky\s+György\w*", "Parlamenti módosító indítványok kormányzati véleményezése"),
    ("Ágh Péter", "Képviselő / önkormányzati vezető", "országgyűlési képviselő, Fidelitas-elnök", "OGY", r"\bÁgh\s+Péter\w*", "Költségvetési módosító indítvány véleményezése"),
    ("Pósán László", "Képviselő / önkormányzati vezető", "Debreceni országgyűlési képviselő", "OGY", r"\bPósán\s+László\w*", "Felsőoktatási és költségvetési módosító indítványok"),
    ("Varga József", "Képviselő / önkormányzati vezető", "országgyűlési képviselő", "OGY", r"\bVarga\s+József\w*", "Költségvetési módosító indítvány véleményezése"),
    ("Láng Zsolt", "Képviselő / önkormányzati vezető", "Budapest II. kerület polgármestere, országgyűlési képviselő", "OGY", r"\bLáng\s+Zsolt\w*", "Önkormányzati törvénymódosító indítvány"),
    ("Michl József", "Képviselő / önkormányzati vezető", "Tata polgármestere, országgyűlési képviselő", "Tata / OGY", r"\bMichl\s+József\w*", "Önkormányzati és térségi előterjesztési javaslat"),
    ("Pócs János", "Képviselő / önkormányzati vezető", "Jászsági országgyűlési képviselő", "OGY", r"\bPócs\s+János\w*", "Agrár- és vidékfejlesztési egyeztetés a VM-mel"),
    ("Pálffy István", "Képviselő / önkormányzati vezető", "országgyűlési képviselő (KDNP)", "OGY", r"\bPálffy\s+István\w*", "Média- és kulturális tárgyú parlamenti javaslatok"),
    # --- 6. Gazdasági, tudományos és társadalmi szereplők ---
    ("Járai Zsigmond", "Gazdasági / tudományos szereplő", "a Költségvetési Tanács elnöke, volt pénzügyminiszter és MNB-elnök", "Költségvetési Tanács", r"\bJárai\s+Zsigmond\w*", "A miniszterelnöki gazdasági tanácsadó testület meghívottja a kormányülésen"),
    ("Bod Péter Ákos", "Gazdasági / tudományos szereplő", "közgazdász egyetemi tanár, volt ipari miniszter és MNB-elnök", "BCE / Tanácsadó testület", r"\bBod\s+Péter\s+[ÁA]kos\w*", "Gazdaságpolitikai konzultáció meghívottja a kormányülésen"),
    ("Szapáry György", "Gazdasági / tudományos szereplő", "volt MNB-alelnök, miniszterelnöki főtanácsadó, majd washingtoni nagykövet (2011–)", "ME / KÜM", r"\bSzapáry\s+György\w*", "Gazdaságpolitikai tanácsadóként meghívott a kormányülésen"),
    ("Parragh László", "Gazdasági / tudományos szereplő", "a Magyar Kereskedelmi és Iparkamara (MKIK) elnöke", "MKIK", r"\bParragh\s+László\w*", "Kamarai törvény, szakképzés és gazdasági konzultációk"),
    ("Patai Mihály", "Gazdasági / tudományos szereplő", "a Magyar Bankszövetség elnöke, az UniCredit Bank vezérigazgatója", "Magyar Bankszövetség", r"\bPatai\s+Mihály\w*", "Bankadó, végtörlesztés és a Bankszövetséggel kötött megállapodások"),
    ("Erdei Tamás", "Gazdasági / tudományos szereplő", "az MKB Bank vezérigazgatója, korábbi Bankszövetség-elnök", "MKB / Bankszövetség", r"\bErd[ei]i\s+Tamás\w*", "Gazdasági és pénzügyi konzultáció meghívottja"),
    ("Török Ádám", "Gazdasági / tudományos szereplő", "akadémikus közgazdász", "MTA", r"\bTörök\s+[ÁA]dám\w*", "Gazdaságpolitikai tanácsadói konzultáció meghívottja"),
    ("Lámfalussy Sándor", "Gazdasági / tudományos szereplő", "nemzetközi közgazdász, „az euró atyja”", "Nemzetközi pénzügyek", r"\bLámfalussy\w*", "Eurózóna-válság és gazdaságpolitikai konzultációk"),
    ("Rubik Ernő", "Gazdasági / tudományos szereplő", "Kossuth-díjas építész, feltaláló (Bűvös Kocka / Rubik-központ)", "Rubik-központ projekt", r"\bRubik\s+Ernő\w*", "A tervezett budapesti Rubik-központ (Bűvös Kocka) beruházás előkészítése"),
    ("Soros György", "Gazdasági / tudományos szereplő", "üzletember, alapítványi alapító", "Nyílt Társadalom Alapítvány", r"\bSoros\s+György\w*", "A vörösiszap-károsultak javára tett 1 millió dolláros felajánlás / alapítványi döntés"),
    # --- 7. Külföldi és európai uniós politikusok ---
    ("Olli Rehn", "Külföldi / EU-politikus", "az Európai Bizottság gazdasági és pénzügyi biztosa", "Európai Bizottság", r"\bOlli\s+Rehn\w*", "Túlzottdeficit-eljárás (EDP), konvergenciaprogram és hiánycél-egyeztetések"),
    ("Radimir Čačić", "Külföldi / EU-politikus", "Horvátország első miniszterelnök-helyettese és gazdasági minisztere", "Horvátország", r"\b(?:Radimir\s+)?[ČC]a[čc]i[ćc]\w*", "MOL–INA ügy és a kaposvári közlekedési bírósági ítélet következményei (2012. nov.)"),
]


# ==============================================================================
# 2. KÜLFÖLDI ORSZÁGOK SZÓTÁRA (Magyarországon kívül említett államok)
# ==============================================================================
FOREIGN_COUNTRIES: list[tuple[str, str, str, str, str]] = [
    # (Magyar név, ISO3, Régió, Regex, Jellemző témakörök a jegyzőkönyvekben)
    ("Szlovákia", "SVK", "Szomszédos országok", r"\bSzlováki[aá]\w*|\bSzlovák\s+Köztársaság\w*|\bszlovák\s+(?:kormány|fél|határ|gáz|villamos)", "Határkeresztező utak/hidak, gázösszekötő, minősített adatcsere, V4, kettős állampolgárság"),
    ("Románia", "ROU", "Szomszédos országok", r"\bRománi[aá]\w*|\bromán\s+(?:kormány|fél|határ|csatlakozás)", "Schengeni csatlakozás támogatása, M43/Nagylak autópálya-kapcsolat, határon túli ügyek"),
    ("Horvátország", "HRV", "Szomszédos országok", r"\bHorvátország\w*|\bHorvát\s+Köztársaság\w*|\bhorvát\s+(?:csatlakozás|kormány|fél|határ)|\bZágráb\w*", "EU-csatlakozási szerződés lezárása a magyar elnökség alatt, határátkelők, MOL–INA"),
    ("Ausztria", "AUT", "Szomszédos országok", r"\bAusztri[aá]\w*|\bOsztrák\s+Köztársaság\w*|\bosztrák\s+(?:kormány|fél|határ|kancellár)|\bBécs(?:ben|be|i)\b", "Határ menti közlekedési kapcsolatok, Rába-védelem, banki és kétoldalú egyeztetések"),
    ("Ukrajna", "UKR", "Szomszédos országok", r"\bUkrajn[aá]\w*|\bUkrán\s+Miniszteri\b|\bukrán\s+(?:kormány|fél|határ)", "Közúti és vasúti határforgalmi megállapodások, tiszai árvízvédelem, kárpátaljai ügyek"),
    ("Szerbia", "SRB", "Szomszédos országok", r"\bSzerbi[aá]\w*|\bSzerb\s+Köztársaság\w*|\bszerb\s+(?:kormány|fél|határ)", "EU-stabilizációs megállapodás, Ásotthalom–Királyhalom határátkelő, vajdasági támogatások"),
    ("Szlovénia", "SVN", "Szomszédos országok", r"\bSzlovéni[aá]\w*|\bSzlovén\s+Köztársaság\w*|\bszlovén\s+(?:kormány|fél|határ)", "Felsőszölnök–Kétvölgy és rábavidéki határkapcsolatok, közös légtér/infrastruktúra"),
    ("Németország", "DEU", "EU és Nyugat-Európa", r"\bNémetország\w*|\bnémet\s+(?:kormány|kancellár|fél|befektet)|\bBerlin(?:ben|be|i)\b", "Járműipari nagyberuházások (Audi, Mercedes, Bosch), uniós gazdasági kormányzás"),
    ("Franciaország", "FRA", "EU és Nyugat-Európa", r"\bFranciaország\w*|\bFrancia\s+Köztársaság\w*|\bfrancia\s+(?:kormány|elnök|fél)|\bPárizs\w*", "EU-s költségvetési és agrárpolitikai (KAP) tárgyalások, kötelezettségszegési párhuzamok"),
    ("Amerikai Egyesült Államok (USA)", "USA", "Amerika és Óceánia", r"\bAmerikai\s+Egyesült\s+Államok\w*|\bEgyesült\s+Államok\w*|\bUSA\b|\bWashington(?:ban|ba|i)\b", "EU–USA légiközlekedési és adatmegállapodások, Smithsonian Folklife Festival, diplomácia"),
    ("Oroszország", "RUS", "Keleti nyitás és posztszovjet térség", r"\bOroszország\w*|\bOrosz(?:országi)?\s+Föderáció\w*|\borosz\s+(?:kormány|fél|tárgyalás|viszonylat)|\bMoszkv[aá]\w*", "Moszkvai gazdasági és energetikai tárgyalások (Szurgutnyeftyegaz/MOL, gázszállítás)"),
    ("Bulgária", "BGR", "Közép- és Kelet-Európa (V4 / Balkán)", r"\bBulgári[aá]\w*|\bBolgár\s+Köztársaság\w*", "Schengeni csatlakozás előmozdítása a 2011-es magyar EU-elnökség alatt, Duna-stratégia"),
    ("Lengyelország", "POL", "Közép- és Kelet-Európa (V4 / Balkán)", r"\bLengyelország\w*|\bLengyel\s+Köztársaság\w*|\blengyel\s+(?:elnökség|kormány|miniszterelnök)|\bVarsó\w*", "Visegrádi Négyek (V4) együttműködés és a 2011. második félévi lengyel EU-elnökség"),
    ("Csehország", "CZE", "Közép- és Kelet-Európa (V4 / Balkán)", r"\bCsehország\w*|\bCseh\s+Köztársaság\w*|\bcseh\s+kormány", "Minősített adatok cseréjéről és kölcsönös védelméről szóló egyezmény, V4-koordináció"),
    ("Egyesült Királyság (Nagy-Britannia)", "GBR", "EU és Nyugat-Európa", r"\bEgyesült\s+Királyság\w*|\bNagy-Britanni[aá]\w*|\blondoni\s+(?:nyári\s+)?olimpi\w*", "2012. évi londoni nyári olimpiai játékok és EU-s pénzügyi tárgyalások"),
    ("Kína", "CHN", "Ázsia és Távol-Kelet", r"\bKín[aá](?:i\s+Népköztársaság|ban|ba|val|ról|nak|\b)|\bkínai\s+(?:miniszterelnök|kormány|fél|tárgyalás|látogatás)|\bPeking\w*", "Keleti nyitás, kínai miniszterelnöki látogatás, pénzügyi és vasúti/logisztikai megállapodások"),
    ("Belgium", "BEL", "EU és Nyugat-Európa", r"\bBelgium\w*|\bBelga\s+Királyság\w*|\bbelga\s+elnökség", "Spanyol–belga–magyar EU-elnökségi trió (2010–2011) átadás-átvétele"),
    ("Spanyolország", "ESP", "EU és Nyugat-Európa", r"\bSpanyolország\w*|\bSpanyol\s+Királyság\w*|\bspanyol\s+elnökség", "Spanyol–belga–magyar EU-elnökségi trió és eurózóna-hiányeljárások"),
    ("Norvégia", "NOR", "EU és Nyugat-Európa", r"\bNorvégi[aá]\w*|\bNorvég\s+Királyság\w*|\bNorvég\s+Finanszírozási\b", "Norvég Finanszírozási Mechanizmus és EGT-alapok kétoldalú megállapodásai"),
    ("Svájc", "CHE", "EU és Nyugat-Európa", r"\bSvájc(?:ban|ba|cal|i\s+Államszövetség|\b)|\bSvájci-Magyar\s+Együttműködési", "Svájci–Magyar Együttműködési Program és adóügyi megállapodások (CHF devizahitelek mellett)"),
    ("Vatikán (Apostoli Szentszék)", "VAT", "EU és Nyugat-Európa", r"\bVatikán\w*|\bSzentszék\w*", "A vatikáni szerződés (1997) módosítása és egyházi felsőoktatási/finanszírozási megállapodás"),
    ("Afganisztán", "AFG", "Keleti nyitás és Közel-Kelet", r"\bafganisztán\w*", "Magyar Honvédség tartományi újjáépítési csoport (PRT) és ISAF katonai szerepvállalás"),
    ("Koszovó", "XKX", "Közép- és Kelet-Európa (V4 / Balkán)", r"\bKoszov[oó]\w*", "Koszovó feletti magaslégtér ellenőrzése (HungaroControl / NATO megbízás) és békefenntartás"),
    ("Izland", "ISL", "EU és Nyugat-Európa", r"\bIzland\w*", "EGT Finanszírozási Mechanizmus (Izland, Liechtenstein, Norvégia) és EU-csatlakozási tárgyalás"),
    ("Liechtenstein", "LIE", "EU és Nyugat-Európa", r"\bLiechtenstein\w*", "EGT Finanszírozási Mechanizmus megállapodásai"),
    ("Olaszország", "ITA", "EU és Nyugat-Európa", r"\bOlaszország\w*|\bOlasz\s+Köztársaság\w*", "EU-tagállami nemzetközi egyezmények és eurózóna-válságkezelés"),
    ("Japán", "JPN", "Ázsia és Távol-Kelet", r"\bJapán(?:ban|ba|nal|nak|ról|\b)|\bjapán\s+(?:hitel|kormány|befektet)", "Ipari befektetések (Suzuki) és önkormányzati „japán hitel” konstrukciók vizsgálata"),
    ("Törökország", "TUR", "Keleti nyitás és Közel-Kelet", r"\bTörökország\w*|\bTörök\s+Köztársaság\w*", "Kétoldalú gazdasági és közlekedési kapcsolatok"),
    ("Izrael", "ISR", "Keleti nyitás és Közel-Kelet", r"\bIzrael\w*", "Kétoldalú tudományos, oktatási és biztonságpolitikai egyeztetések"),
    ("Azerbajdzsán", "AZE", "Keleti nyitás és posztszovjet térség", r"\bAzerbajdzsán\w*|\bBaku\w*", "Keleti nyitás, energetikai együttműködés (AGRl) és EU–Azerbajdzsán partnerség"),
    ("Grúzia (Georgia)", "GEO", "Keleti nyitás és posztszovjet térség", r"\bGrúzi[aá]\w*|\bGeorgi[aá]\w*", "Keleti Partnerség és EU–Grúzia társulási/légiközlekedési megállapodások"),
    ("Dél-Korea (Koreai Köztársaság)", "KOR", "Ázsia és Távol-Kelet", r"\bKoreai\s+Köztársaság\w*|\bDél-Kore[aá]\w*", "EU–Koreai Köztársaság szabadkereskedelmi egyezmény és ipari befektetések (Hankook)"),
    ("Egyiptom", "EGY", "Afrika és Közel-Kelet", r"\bEgyiptom\w*", "Az egyiptomi magyar buszbaleset áldozatainak hazaszállítása és arab tavasz konzuli védelem"),
    ("Szíria", "SYR", "Keleti nyitás és Közel-Kelet", r"\bSzíri[aá]\w*", "A szíriai polgárháborús válság nemzetközi és konzuli biztonsági áttekintése (2012)"),
    ("Portugália", "PRT", "EU és Nyugat-Európa", r"\bPortugáli[aá]\w*|\bPortugál\s+Köztársaság\w*", "EU-s többoldalú megállapodások és eurózóna pénzügyi stabilitás"),
    ("Finnország", "FIN", "EU és Nyugat-Európa", r"\bFinnország\w*|\bFinn\s+Köztársaság\w*", "EU-tagállami nemzetközi szerződések"),
    ("Svédország", "SWE", "EU és Nyugat-Európa", r"\bSvédország\w*|\bSvéd\s+Király\w*", "Gripen vadászrepülőgép-lízing és EU-tagállami szerződések"),
    ("Lettország", "LVA", "Közép- és Kelet-Európa (V4 / Balkán)", r"\bLettország\w*|\bLett\s+Köztársaság\w*", "EU-tagállami többoldalú megállapodások"),
    ("Litvánia", "LTU", "Közép- és Kelet-Európa (V4 / Balkán)", r"\bLitváni[aá]\w*|\bLitván\s+Köztárs\w*", "EU-tagállami többoldalú megállapodások és 2011-es elnökségi együttműködés"),
    ("Albánia", "ALB", "Közép- és Kelet-Európa (V4 / Balkán)", r"\bAlbáni[aá]\w*|\bAlbán\s+Köztársaság\w*", "Nyugat-balkáni EU-stabilizációs és társulási megállapodás"),
    ("Mexikó", "MEX", "Amerika és Óceánia", r"\bMexik[oó]\w*", "EU–Mexikó gazdasági partnerségi és koordinációs megállapodás"),
    ("Új-Zéland", "NZL", "Amerika és Óceánia", r"\bÚj-Zéland\w*", "Magyarország és Új-Zéland közötti ideiglenes munkavállalási (Working Holiday) egyezmény"),
    ("Görögország", "GRC", "EU és Nyugat-Európa", r"\bGörögország\w*|\bGörög\s+Köztársaság\w*|\bgörög\s+(?:válság|adósság)", "Eurózóna-adósságválság és uniós pénzügyi mentőcsomagok hatása"),
    ("Írország", "IRL", "EU és Nyugat-Európa", r"(?<!Észak-)(?<!ZDk-)\bÍrország\w*", "Európai pénzügyi stabilitási mechanizmus és EU-tagállami egyezmények"),
    ("Ciprus", "CYP", "EU és Nyugat-Európa", r"\bCiprus\w*", "2012. második félévi ciprusi EU-elnökség és többoldalú egyezmények"),
    ("Dánia", "DNK", "EU és Nyugat-Európa", r"\bDáni[aá]\w*|\bDán\s+Királyság\w*|\bdán\s+elnökség", "2012. első félévi dán EU-elnökség és többoldalú megállapodások"),
    ("Hollandia", "NLD", "EU és Nyugat-Európa", r"\bHollandi[aá]\w*|\bHolland\s+Királyság\w*", "EU-tagállami megállapodások és schengeni viták"),
    ("Kazahsztán", "KAZ", "Keleti nyitás és posztszovjet térség", r"\bKazahsztán\w*|\bKazah\s+Köztársaság\w*", "Keleti nyitás és kétoldalú mezőgazdasági/energetikai kapcsolatok"),
    ("Vietnám", "VNM", "Ázsia és Távol-Kelet", r"\bVietn[aá]m\w*", "Keleti nyitás és kétoldalú együttműködés"),
    ("India", "IND", "Ázsia és Távol-Kelet", r"\bIndi[aá](?:i\s+Köztársaság|ban|ba|val|\b)", "Kétoldalú gazdasági kapcsolatok (pl. TATA / ipari beruházások)"),
]


# GeoNames ADM1 kód -> Magyar megyenév
ADM1_TO_COUNTY = {
    "01": "Bács-Kiskun",
    "02": "Baranya",
    "03": "Békés",
    "04": "Borsod-Abaúj-Zemplén",
    "05": "Budapest",
    "06": "Csongrád",
    "07": "Debrecen / Hajdú-Bihar",
    "08": "Fejér",
    "09": "Győr-Moson-Sopron",
    "10": "Hajdú-Bihar",
    "11": "Heves",
    "12": "Komárom-Esztergom",
    "13": "Miskolc / Borsod-Abaúj-Zemplén",
    "14": "Nógrád",
    "15": "Pécs / Baranya",
    "16": "Pest",
    "17": "Somogy",
    "18": "Szabolcs-Szatmár-Bereg",
    "19": "Szeged / Csongrád",
    "20": "Jász-Nagykun-Szolnok",
    "21": "Tolna",
    "22": "Vas",
    "23": "Veszprém",
    "24": "Zala",
}


def normalize_county_name(adm1: str, place_name: str) -> str:
    raw = ADM1_TO_COUNTY.get(adm1, "Pest")
    if "/" in raw:
        return raw.split("/")[1].strip()
    if place_name == "Budapest":
        return "Budapest"
    return raw


def main() -> None:
    with gzip.open(CORPUS_V2_GZ, "rt", encoding="utf-8") as f:
        meetings = json.load(f)

    # Betöltjük a 4A/4B pontos címlapi jelenléti adatokat is, hogy a kormánytagok/államtitkárok
    # ülésszáma a tisztség szerinti címlapi megjelenéseket is hiánytalanul tükrözze
    min_att_by_name: dict[str, int] = {}
    if (ELEMZES_DIR / "stat_4a_miniszteri_jelenlet.csv").exists():
        with (ELEMZES_DIR / "stat_4a_miniszteri_jelenlet.csv").open("r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                min_att_by_name[r["person"]] = min_att_by_name.get(r["person"], 0) + int(r["present_total"])

    noncab_by_name: dict[str, int] = {}
    if (ELEMZES_DIR / "stat_4b_nem_kormanytagok.csv").exists():
        with (ELEMZES_DIR / "stat_4b_nem_kormanytagok.csv").open("r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                noncab_by_name[r["name"]] = max(noncab_by_name.get(r["name"], 0), int(r["meetings_count"]))

    # ==========================================================================
    # 7A: KI KICSODA TÁBLÁZAT
    # ==========================================================================
    def strip_acc(s: str) -> str:
        import unicodedata
        return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")

    who_rows: list[dict] = []
    for person, cat, office, inst, pat, ctx_note in PROSOPOGRAPHY:
        rx = re.compile(strip_acc(pat), flags=re.I)
        m_indices: set[int] = set()
        years_set: set[int] = set()
        mentions = 0
        on_cover = False
        in_body = False

        for idx, m in enumerate(meetings, start=1):
            yr = int(m["year"])
            cov_txt = strip_acc("\n".join(p["text"] for p in m["pages"] if p.get("is_cover")))
            bod_txt = strip_acc("\n".join(p["text"] for p in m["pages"] if not p.get("is_cover")))
            c_hits = len(rx.findall(cov_txt))
            b_hits = len(rx.findall(bod_txt))
            if c_hits > 0:
                on_cover = True
            if b_hits > 0:
                in_body = True
            if c_hits + b_hits > 0:
                m_indices.add(idx)
                years_set.add(yr)
                mentions += c_hits + b_hits

        eff_meetings = max(
            len(m_indices),
            min_att_by_name.get(person, 0),
            noncab_by_name.get(person, 0),
        )
        eff_mentions = max(mentions, eff_meetings)
        if eff_meetings == 0:
            continue

        yrs_fallback = (
            f"{min(years_set)}–{max(years_set)}"
            if len(years_set) > 1
            else (str(min(years_set)) if years_set else "2010–2012")
        )
        if cat == "Kormánytag":
            years_str = "2010–2012" if eff_meetings >= 50 else yrs_fallback
            role_mode = "Kormánytag (címlapi jelenlét és előterjesztő)"
        elif on_cover and in_body:
            years_str = yrs_fallback
            role_mode = "Címlapi résztvevő / helyettes és szöveges említés"
        elif on_cover:
            years_str = yrs_fallback
            role_mode = "Címlapi jelenlévő / miniszterhelyettesítő"
        else:
            years_str = yrs_fallback
            role_mode = "Napirendi meghívott / jegyzőkönyvi említés"

        who_rows.append(
            {
                "person": person,
                "category": cat,
                "office": office,
                "institution": inst,
                "meetings_count": eff_meetings,
                "mentions_count": eff_mentions,
                "years_active": years_str,
                "role_in_minutes": role_mode,
                "notable_context": ctx_note,
            }
        )

    cat_rank = {
        "Kormánytag": 1,
        "Államtitkár / szóvivő": 2,
        "Kormánybiztos / biztos": 3,
        "Közjogi méltóság / intézményvezető": 4,
        "Képviselő / önkormányzati vezető": 5,
        "Gazdasági / tudományos szereplő": 6,
        "Külföldi / EU-politikus": 7,
    }
    who_rows.sort(key=lambda r: (cat_rank.get(r["category"], 9), -r["meetings_count"], -r["mentions_count"], r["person"]))
    write_csv(ELEMZES_DIR / "stat_7a_ki_kicsoda.csv", list(who_rows[0].keys()), who_rows)

    # ==========================================================================
    # 7B: MAGYARORSZÁGI TELEPÜLÉSEK ÉS MEGYÉK (HŐTÉRKÉP ADATBÁZIS)
    # ==========================================================================
    with gzip.open(SETTLEMENTS_GAZETTEER_GZ, "rt", encoding="utf-8") as gz_f:
        raw_gaz = json.load(gz_f)
    places: dict[str, tuple[float, float, int, str, str]] = {
        name: (float(v[0]), float(v[1]), int(v[2]), str(v[3]), str(v[4])) for name, v in raw_gaz.items()
    }

    STOP_PLACES = {
        "Sé", "Bő", "Tát", "Kék", "Rém", "Úri", "Bátor", "Polgár", "Ács", "Vas", "Magyar", "Nemes",
        "Szabad", "Búcsú", "Kutas", "Tök", "Szőke", "Mór", "Áll", "Ér", "Őr", "Öcs", "Ág", "Bán",
        "Tábor", "Kocs", "Sás", "Hét", "Bőcs", "Pér", "Bér", "Dég", "Fáj", "Gic", "Kup", "Lád", "Mád",
        "Nadap", "Und", "Zók", "Kám", "Rum", "Tab", "Ukk", "Zám", "Kastély", "Center", "Balsa",
        "Darány", "Tivadar", "Patak", "Hajós", "Liget", "Székely", "Almás", "Vasas", "Aszód", "Bereg",
        "Egyed", "Erzsébet", "Lovas", "Királyság", "Hullámtér", "Balaton", "Császár", "Foglalás",
        "Halász", "Kovács", "Varga", "Balog", "Budai", "Tamási", "Pálháza", "Sándor", "István",
        "János", "Péter", "Károly", "Ferenc", "Miklós", "Zoltán", "László", "György", "András",
        "Gábor", "Csaba", "Imre", "Lajos", "Antal", "Bence", "Máté", "Ádám", "Árpád", "Gyula",
        "Baross", "Wekerle", "Rákóczi", "Kossuth", "Petőfi", "Széchenyi", "Táncsics", "Arany",
        "Forster", "Batthyány", "Bethlen", "Zichy", "Teleki", "Károlyi", "Esterházy",
        "Martonyi", "Semjén", "Orbán", "Pintér", "Matolcsy", "Fellegi", "Fazekas", "Hende",
        "Lázár", "Simor", "Tarlós", "Patai", "Bóka", "Kara", "Pósán", "Kozma", "Pesti", "Kocsis",
        "Mező", "Erkel", "Borkai", "Ágh", "Pócs", "Láng", "Völner", "Papp", "Szász", "Tállai",
        "Soltész", "Kontrát", "Rétvári", "Fónagy", "Németh", "Nagy", "Kis", "Kiss", "Tóth", "Szabó",
        "Horváth", "Molnár", "Farkas", "Takács", "Juhász", "Mészáros", "Simon", "Rácz", "Fekete",
        "Török", "Vincze", "Hegedűs", "Somogyi", "Fodor", "Király", "Gulyás", "Biró", "Bíró",
        "Sipos", "Magyari", "Bognár", "Kelemen", "Orosz", "Lengyel", "Német", "Horvát", "Cseh",
        "Román", "Szlovák", "Szerb", "Görög", "Tatár", "Oláh", "Nógrád", "Békés", "Tolna", "Heves",
        "Baranya", "Somogy", "Zala", "Fejér", "Csongrád", "Komárom",
    }
    ALLOW_SHORT = {"Paks", "Vác", "Ózd", "Érd", "Göd", "Fót", "Bük", "Pápa", "Győr", "Pécs", "Makó", "Tata", "Ajka", "Baja", "Eger", "Vát"}
    cand_places = {p for p in places if p not in STOP_PLACES and (len(p) >= 5 or p in ALLOW_SHORT)}

    suffixes = ("ban", "ben", "ra", "re", "ról", "ről", "ba", "be", "on", "en", "ön", "i", "tól", "től", "nak", "nek", "val", "vel", "ért", "ig", "nál", "nél", "")
    SPECIAL_ADJ = {
        "ózdi": "Ózd",
        "egri": "Eger",
        "váci": "Vác",
        "pécsi": "Pécs",
        "paksi": "Paks",
        "makói": "Makó",
        "bajai": "Baja",
        "ajkai": "Ajka",
        "tatai": "Tata",
        "győri": "Győr",
        "budapesti": "Budapest",
        "fővárosi": "Budapest",
        "székesfehérvári": "Székesfehérvár",
        "sfehérvár": "Székesfehérvár",
    }

    place_mentions: Counter = Counter()
    place_meetings: dict[str, set[int]] = defaultdict(set)
    place_context: dict[str, str] = {}

    for m_idx, m in enumerate(meetings, start=1):
        txt = "\n".join(p["text"] for p in m["pages"] if not p.get("is_cover"))
        # Távolítsuk el a keltezési láblécet ('Budapest, 2011. ...'), hogy csak a tartalmi említések számítsanak!
        txt = re.sub(r"Budapest\s*,\s*(?:201\d|2\b)[^\n]{0,38}", "", txt)
        txt = re.sub(r"Velencei\s+Bizottság\w*", "", txt, flags=re.I)

        for w in re.finditer(r"\b([A-ZÁÉÍÓÖŐÚÜŰa-záéíóöőúüű][a-záéíóöőúüűA-ZÁÉÍÓÖŐÚÜŰ]{2,})\b", txt):
            tok = w.group(1)
            tl = tok.lower()
            is_cap = tok[0].isupper()
            matched = None
            if tl in SPECIAL_ADJ:
                if tl == "győri" and "Enikő" in txt[w.end() : w.end() + 14]:
                    continue
                matched = SPECIAL_ADJ[tl]
            elif is_cap and tok in cand_places:
                matched = tok
            else:
                cap_tok = tok[0].upper() + tok[1:]
                test_tok = cap_tok if (not is_cap and tok.endswith("i") and len(tok) >= 5) else (tok if is_cap else "")
                if test_tok:
                    for suf in suffixes[:-1]:
                        if test_tok.endswith(suf) and len(test_tok) - len(suf) >= 3:
                            stem = test_tok[:-len(suf)]
                            if stem in cand_places:
                                matched = stem
                                break
                            if stem.endswith("á") and (stem[:-1] + "a") in cand_places:
                                matched = stem[:-1] + "a"
                                break
                            if stem.endswith("é") and (stem[:-1] + "e") in cand_places:
                                matched = stem[:-1] + "e"
                                break
                    if not matched and is_cap:
                        for spec, base in [("Pécsett", "Pécs"), ("Győrött", "Győr"), ("Vácott", "Vác"), ("Gyoma", "Gyomaendrőd")]:
                            if tok.startswith(spec) and base in places:
                                matched = base
                                break
            if matched:
                place_mentions[matched] += 1
                place_meetings[matched].add(m_idx)
                if matched not in place_context:
                    snip = re.sub(r"\s+", " ", txt[max(0, w.start() - 32) : min(len(txt), w.end() + 48)]).strip()
                    place_context[matched] = snip

    place_rows: list[dict] = []
    county_agg: dict[str, Counter] = defaultdict(Counter)

    for pname, mcnt in place_mentions.most_common():
        lat, lon, pop, fcode, county = places[pname]
        mtg_cnt = len(place_meetings[pname])
        # Csillapított hőtérképi súly (hogy Budapest 180+ említése ne nyomja el teljesen a vidéki gócpontokat, de a legerősebb maradjon)
        heat_w = round(math.log2(1.0 + mcnt) * (1.35 if pname != "Budapest" else 1.15), 3)
        place_rows.append(
            {
                "place": pname,
                "county": county,
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "population": pop,
                "meetings_count": mtg_cnt,
                "mentions_count": mcnt,
                "heatmap_weight": heat_w,
                "sample_context": place_context[pname],
            }
        )
        county_agg[county]["places_count"] += 1
        county_agg[county]["mentions_count"] += mcnt
        county_agg[county]["meetings_sum"] += mtg_cnt

    write_csv(ELEMZES_DIR / "stat_7b_magyar_telepulesek.csv", list(place_rows[0].keys()), place_rows)

    county_rows = [
        {
            "county": cname,
            "places_count": st["places_count"],
            "mentions_count": st["mentions_count"],
        }
        for cname, st in sorted(county_agg.items(), key=lambda kv: kv[1]["mentions_count"], reverse=True)
    ]
    write_csv(ELEMZES_DIR / "stat_7b_megyek_osszesito.csv", ["county", "places_count", "mentions_count"], county_rows)

    # ==========================================================================
    # 7C: KÜLFÖLDI ORSZÁGOK LISTÁJA
    # ==========================================================================
    country_rows: list[dict] = []
    for cname, iso3, region, pat, topics_desc in FOREIGN_COUNTRIES:
        rx = re.compile(pat, flags=re.I)
        m_set: set[int] = set()
        yrs_set: set[int] = set()
        tot_hits = 0
        sample_snip = ""
        for m_idx, m in enumerate(meetings, start=1):
            txt = "\n".join(p["text"] for p in m["pages"] if not p.get("is_cover"))
            # Szűrjük ki a Szuverén Máltai Lovagrendet és a Máltai Szeretetszolgálatot Málta állam alól
            if iso3 == "MLT":
                txt = re.sub(r"Máltai\s+(?:Szeretetszolg\w*|Szent\s+János)", "", txt, flags=re.I)
            hits = list(rx.finditer(txt))
            if hits:
                m_set.add(m_idx)
                yrs_set.add(int(m["year"]))
                tot_hits += len(hits)
                if not sample_snip:
                    h0 = hits[0]
                    sample_snip = re.sub(r"\s+", " ", txt[max(0, h0.start() - 28) : min(len(txt), h0.end() + 48)]).strip()
        if tot_hits > 0:
            country_rows.append(
                {
                    "country": cname,
                    "iso3": iso3,
                    "region": region,
                    "meetings_count": len(m_set),
                    "mentions_count": tot_hits,
                    "years": ", ".join(str(y) for y in sorted(yrs_set)),
                    "key_topics": topics_desc,
                    "sample_context": sample_snip[:160],
                }
            )

    country_rows.sort(key=lambda r: (-r["meetings_count"], -r["mentions_count"], r["country"]))
    for rank_i, r in enumerate(country_rows, start=1):
        r["rank"] = rank_i
    col_order_7c = ["rank", "country", "iso3", "region", "meetings_count", "mentions_count", "years", "key_topics", "sample_context"]
    write_csv(ELEMZES_DIR / "stat_7c_kulfoldi_orszagok.csv", col_order_7c, country_rows)

    # Weboldal JSON adatfájlok mentése
    DOCS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DOCS_DATA_DIR / "who_is_who.json").write_text(json.dumps(who_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    (DOCS_DATA_DIR / "hungary_places.json").write_text(
        json.dumps({"places": place_rows, "counties": county_rows}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (DOCS_DATA_DIR / "foreign_countries.json").write_text(
        json.dumps(country_rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"=== 7A: KI KICSODA === ({len(who_rows)} valós személy azonosítva)")
    by_cat = Counter(r["category"] for r in who_rows)
    for k, v in by_cat.items():
        print(f"  - {k}: {v} fő")

    print(f"\n=== 7B: MAGYAR TELEPÜLÉSEK === ({len(place_rows)} település, {len(county_rows)} megye/főváros)")
    for r in place_rows[:18]:
        print(f"  * {r['place']} ({r['county']}): {r['mentions_count']} említés, {r['meetings_count']} ülés")

    print(f"\n=== 7C: KÜLFÖLDI ORSZÁGOK === ({len(country_rows)} ország)")
    for r in country_rows[:20]:
        print(f"  {r['rank']:2d}. {r['country']} ({r['iso3']}): {r['meetings_count']} ülés, {r['mentions_count']} említés | {r['key_topics'][:55]}")


if __name__ == "__main__":
    main()
