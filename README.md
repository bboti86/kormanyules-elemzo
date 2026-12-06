# Kormányülés-elemző · 2010–2012

A nemrég nyilvánosságra hozott magyar **kormányülési összefoglalók** (második Orbán-kormány, 2010. május – 2012. december) letöltését, teljes szöveges OCR-feldolgozását, statisztikai elemzését, vizualizációját és **AI/MCP-szerveres lekérdezhetőségét** tartalmazó projekt.

Az eredmény egy **GitHub Pages**-en közzétehető, magyarázó szövegekkel összekötött adatújságírói weboldal (`docs/`), amelynek tetején egy **élő adatforrás-kapcsolóval** egyetlen kattintással váltható az összes diagram, CSV-letöltés és interaktív táblázat az **eredeti sima OCR (`v1`, 98 DPI)** és a **nagy felbontású, AI-feljavított OCR (`v2`, 185–200 DPI + 90 képi oldalrekonstrukció + AI-lektorálás)** között. Az oldal **19 darab R (`ggplot2` + `viridis`) diagramon**, három interaktív név- és térinformatikai táblázaton és egy teljes ülés-keresőn keresztül mutatja be, mikor, milyen hosszan, kiknek az előterjesztésében, kiknek a helyettesítésével, milyen határidőkkel, milyen zárt (`2000/3000-es`) határozatokkal, mely magyar településekről, mely külföldi országokról és mennyi adófizetői bérköltséggel tárgyalt a Kormány – kiegészítve egy **MCP szerverrel** (`mcp_server/`), amelyen keresztül AI-eszközök közvetlenül lekérdezhetik a teljes adatbázist.

## Az adatállomány számokban

| Mutató | Érték |
| :--- | ---: |
| Közzétett kormányülések | **126** (2010: 31 · 2011: 48 · 2012: 47) |
| Időszak | 2010. május 31. – 2012. december 19. |
| PDF-oldalak összesen | 1 110 (ebből 1 041 érdemi, 69 üres hátoldal) |
| OCR-korpuszok (`v1` érintetlen + párhuzamos `v2`) | `v1` (98 DPI) + `v2` (185–200 DPI + 90 képi oldalátirat + AI-lektori javítás) |
| Tárgyalt napirendi témák és alpontok | 2 885 |
| Strukturált napirendi blokkok (döntéstípussal) | 2 508 |
| Miniszteri előterjesztések | 2 614 (2 323 egyéni + 291 közös) |
| „Ki kicsoda” prozopográfiai névtár | **116** valós személy pontos tisztséggel (7 kategóriában) |
| Magyarországi települések a hőtérképen | **88** település GPS-koordinátával (**474** tartalmi említés 20 megyében/fővárosban) |
| Említett külföldi országok | **44** ország (**178** ülés-szintű előfordulás, **284** említés) |
| Határidős jegyzőkönyvi feladatok (`Határidő:`) | **581** (33,9%-uk ≤7 napos, 48 db szó szerint `azonnal`) |
| Zárt (`2000/3000-es`) és minősített/NB ügyek | **29** (köztük 5 db `3000-es` zárt vagyoni/banki/műkincs határozat) |
| *„Napirend előtt”* szóbeli tájékoztatók | **69/126 ülésen (54,8%)**, összesen **166** szóbeli megszólalás |
| Számszerűsített költségvetési napirendi blokkok | **61** (54 operatív tétel = **613,0 Mrd Ft** + makroköltségvetési keretek) |
| Ülésezéssel töltött összesített idő | **780,5 óra** (legrövidebb: 10 perc · leghosszabb: 23 óra 40 perc) |
| Teljes munkáltatói személyi bérköltség (2010–2012) | **102,04 millió Ft** (2026-os kormányzati bérszinten: 360,18 millió Ft) |

## A weboldal tartalma (`docs/`)

| Fejezet | Ábra | Tartalom |
| :--- | :--- | :--- |
| I. Ülésezési ritmus | 1. ábra | Három egymás alatti éves idővonal + ülésenkénti témaszám *violin plot*-tal |
| | 2. ábra | Hónap × év intenzitási hőtérkép |
| II. Kormánytagok és tárcák | 3. ábra | Kormánytagok (személy – tisztség) **egyéni** előterjesztései ülésenként |
| | 4. ábra | Kormánytagok **összes** (egyéni + közös) előterjesztése ülésenként |
| | 5. ábra | Minisztériumi aktivitás és tárcaközi egyeztetési mátrix |
| III. Témák, döntések, munkarend | 6. ábra | Szakterületek negyedéves és éves megoszlása |
| | 7. ábra | Döntéstípusok (elfogadás, vita/tudomásul vétel, levétel/elnapolás, két ülés közötti döntés) |
| | 8. ábra | Ülések napszaki sávja, időtartam *violin plot* és jelenléti mutatók |
| IV. Korszakhatárok | 9. ábra | 15 kiemelt politikai, pénzügyi és intézményi ügy idővonala |
| V. Rekordok, helyettesítések és bérköltség | 10. ábra | Miniszteri jelenléti fegyelem, hiányzások és államtitkári helyettesítési párok |
| | 11. ábra | Nem kormánytag résztvevők (címlapi államtitkári mag + külső közjogi méltóságok, biztosok) |
| | 12. ábra | Adófizetői bérköltség miniszterenként, ülésenként (*violin plot*) és évenként (+ 2026-os bérösszevetés) |
| | 13. ábra | Visszatérő kulcstémák toplistája, tárcánkénti „visszadobási” arány és a 7 hétvégi rendkívüli ülés |
| VI. Kulisszák és milliárdok | 14. ábra | Határidő-szigor (`Határidő: azonnal`) tárcánként + átfutási napok *violin plot* eloszlása |
| | 15. ábra | Nyilvános jogforrások vs. belső döntések és a 29 zárt (`2000/3000-es`) / minősített ügy idővonala |
| | 16. ábra | *„Napirend előtt”* szóbeli miniszteri tájékoztatók felszólalói, témái, éves aránya (0–100%) és idővonala |
| | 17. ábra | Forintösszegek szövegbányászata: tárcánkénti `log10` *violin plot*, szakterületi összegek és top 10 tétel |
| VII. Ki kicsoda, Magyarország-hőtérkép és külföld | 18. ábra | **Ki kicsoda interaktív táblázat** (116 személy) + **Magyarország földrajzi hőtérkép (heatmap overlay)** és 88 település interaktív listája |
| | 19. ábra | **Külföldi országok térképe és toplistája** + mind a **44 említett külföldi ország** kereshető táblázata |
| VIII. Adatböngésző | – | Ékezetfüggetlen kereső mind a 126 ülés napirendi pontjai, idősávjai és bérköltsége között, linkkel az eredeti PDF-re |

Minden ábra nagyítható, és letölthető SVG, PNG, valamint a mögöttes CSV formátumban is. A weboldal tisztán statikus (HTML + CSS + JavaScript, build lépés nélkül).

## Repository felépítése

```text
kormanyules-elemzo/
├── letolto_program/                 # 1. lépés: PDF-ek letöltése és rendszerezése
│   ├── kormanyulesek_letolto.py     #   függőségmentes letöltő és katalogizáló
│   ├── evszam_osszeallito.py        #   évenkénti, könyvjelzőzött PDF-összefűző
│   ├── gdrive_feltolto.py           #   Google Drive szinkronizáló
│   ├── sources.json                 #   forrásoldalak (kormany.hu)
│   └── README.md
├── elemzes/                         # 2–4. lépés: OCR, kinyerés, R-diagramok
│   ├── full_ocr_pipeline.py         #   vízjel-szűrés + Tesseract (hun) OCR (v1)
│   ├── cover_hires_ocr.py           #   200 DPI második OCR a 126 címlap jelenléti ívére
│   ├── hires_ocr_v2_pipeline.py     #   párhuzamos v2 nagy felbontású (185–200 DPI + Gauss) OCR
│   ├── build_ai_corrected_v2.py     #   párhuzamos v2 AI-lektorált korpusz és kormanyulesek_v2.sqlite építő
│   ├── extract_topics.py            #   ülésenkénti témaszám
│   ├── extract_presenters.py        #   előterjesztők (személy + tisztség, egyéni/közös)
│   ├── extract_deep_analytics.py    #   szakterület, döntéstípus, időtartam, jelenlét, kulcsügyek
│   ├── extract_extremes_and_costs.py #  rekordok, helyettesítések, meghívottak és bérköltségek
│   ├── extract_four_extras.py       #   határidők, zárt 2000/3000-es határozatok, napirend előtt, milliárdok
│   ├── extract_entities_geo_countries.py # Ki kicsoda (116 fő), magyar települések (88 db) és külföldi országok (44 db)
│   ├── build_sqlite_db.py           #   SQLite + FTS5 teljes szöveges és analitikai adatbázis (33 tábla)
│   ├── build_web_data.py            #   ábrák és kereső-adatok másolása a docs/ (és docs/assets_v2) alá
│   ├── build_ai_changes_report.py   #   v1 vs. v2 kimenetek összevetése („Mit változtatott az AI-javítás?”)
│   ├── plot_idovonal_ggplot.R       #   1. ábra
│   ├── plot_kormanytagok_ggplot.R   #   3–4. ábra
│   ├── plot_deep_analytics_ggplot.R #   2., 5–9. ábra
│   ├── plot_extremes_and_costs_ggplot.R # 10–13. ábra
│   ├── plot_four_extras_ggplot.R    #   14–17. ábra
│   ├── plot_geo_and_countries_ggplot.R  # 18–19. ábra (Magyarország-hőtérkép + külföldi országok térképe)
│   ├── plot_ai_changes_ggplot.R     #   20. ábra (az AI-javítás hatása a fő mutatókra és kormánytagokra)
│   ├── plot_ocr_v2_comparison_ggplot.R  # 21. ábra (v1 vs. v2 OCR minőség-összevető ábra)
│   ├── *.png / *.svg / *.csv        #   generált ábrák és statisztikai táblák (elemzes/ és elemzes/v2/)
│   └── README.md
├── mcp_server/                      # AI / Model Context Protocol (MCP) szerver
│   ├── kormanyules_mcp_server.py    #   15 lekérdező tool + 2 resource (v1 + párhuzamos v2 keresés)
│   ├── requirements.txt
│   └── README.md
├── data/                            # Feldolgozott adattermékek (v1 érintetlen + párhuzamos v2 kiadás)
│   ├── kormanyulesek_2010_2012_full_ocr.json.gz       # v1: eredeti (98 DPI) teljes OCR-korpusz
│   ├── kormanyulesek_2010_2012_hires_ocr_v2.json.gz   # v2 nyers: 185–200 DPI + Gauss-pecsétszűrt OCR
│   ├── kormanyulesek_2010_2012_ai_javitott_v2.json.gz # v2 AI-javított: 90 képi oldalrekonstrukció + 2 640 javítás
│   ├── ai_visual_and_lexical_patches_v2.json          # tételes AI-lektori szabálykészlet és képi oldalátiratok
│   ├── ocr_javitasi_naplo_v2.json                     # v1 -> v2 változásnapló és statisztika
│   ├── hungary_counties_gadm41.geojson                # Magyarország 20 vármegyéjének/fővárosának GADM 4.1 határa
│   ├── hungary_settlements_gazetteer.json.gz          # Magyar települések GPS-koordinátái és megyéi
│   ├── cover_hires_ocr.json                           # 200 DPI címlapi OCR-korpusz
│   ├── structured_meetings_2010_2012.json             # strukturált ülés- és napirendi adatok (v1)
│   ├── structured_meetings_2010_2012_v2.json          # strukturált ülés- és napirendi adatok (v2)
│   ├── orban_kormany_javadalmazas_2010_2026.json      # törvényi illetmények és KSH átlagbérek (2010–2026)
│   ├── kormanyulesek.sqlite                           # v1 + összes analitikai tábla SQLite FTS5 adatbázis (33 tábla)
│   ├── kormanyulesek_v2.sqlite                        # v2 AI-javított SQLite FTS5 adatbázis
│   └── manifest.json                                  # forrás-PDF-ek listája és URL-jei
├── docs/                            # GitHub Pages weboldal (kapcsolható v1 sima OCR ↔ v2 AI-javított OCR)
│   ├── index.html · index.css · app.js
│   ├── assets/ · assets_v2/         #   v1 és v2 ábrák PNG/SVG formátumban + letölthető CSV táblák
│   └── data/ · data_v2/             #   kereső-JSON-ok + data_v2/ai_changes_summary.json (v1 → v2 kimutatás)
└── .github/workflows/pages.yml      # automatikus Pages-telepítés a main ágról
```

> **Megjegyzés:** A nyers, szkennelt PDF-ek méretük miatt nem kerülnek a repository-ba (`.gitignore`), a letöltő programmal bármikor reprodukálhatóan letölthetők.

## MCP szerver gyors indítása (AI-asszisztensekhez)

Az `mcp_server/kormanyules_mcp_server.py` külső függőség nélkül (`stdio` módban) vagy a hivatalos `mcp` csomaggal (`stdio` / `sse` / `streamable-http`) egyaránt futtatható:

```bash
# Gyors önellenőrzés (mind a 15 MCP eszköz tesztelése)
python3 mcp_server/kormanyules_mcp_server.py --self-test

# Csatlakoztatási útmutató (Claude Desktop, Cursor, VS Code, Antigravity):
# lásd: mcp_server/README.md
```

## A teljes feldolgozás reprodukálása

```bash
# 1. PDF-ek letöltése és évenkénti összefűzése (letoltott_pdfek/)
python3 letolto_program/kormanyulesek_letolto.py
python3 letolto_program/evszam_osszeallito.py

# 2. Teljes oldalas magyar OCR (v1 + v2) és 200 DPI címlap-OCR (megszakítás után folytatható)
python3 elemzes/full_ocr_pipeline.py
python3 elemzes/cover_hires_ocr.py
python3 elemzes/hires_ocr_v2_pipeline.py
python3 -m elemzes.build_ai_corrected_v2

# 3. Strukturált kinyerés és SQLite FTS5 adatbázis (33 tábla)
python3 -m elemzes.extract_topics
python3 -m elemzes.extract_presenters
python3 -m elemzes.extract_deep_analytics
python3 -m elemzes.extract_extremes_and_costs
python3 -m elemzes.extract_four_extras
python3 -m elemzes.extract_entities_geo_countries
python3 -m elemzes.build_sqlite_db

# 4. R-diagramok (1–19. ábra + v2 OCR-összevetés)
Rscript elemzes/plot_idovonal_ggplot.R
Rscript elemzes/plot_kormanytagok_ggplot.R
Rscript elemzes/plot_deep_analytics_ggplot.R
Rscript elemzes/plot_extremes_and_costs_ggplot.R
Rscript elemzes/plot_four_extras_ggplot.R
Rscript elemzes/plot_geo_and_countries_ggplot.R
Rscript elemzes/plot_ocr_v2_comparison_ggplot.R

# 5. Weboldal-adatok frissítése (v1 + v2), v1→v2 változáskimutatás és helyi előnézet
python3 -m elemzes.build_web_data
KORM_OCR_EDITION=v2 python3 -m elemzes.build_web_data
python3 -m elemzes.build_ai_changes_report
Rscript elemzes/plot_ai_changes_ggplot.R elemzes/v2
python3 -m http.server 8080 --directory docs
```

Részletek: [`letolto_program/README.md`](letolto_program/README.md), [`elemzes/README.md`](elemzes/README.md) és [`mcp_server/README.md`](mcp_server/README.md).

## Közzététel GitHub Pages-en

A `.github/workflows/pages.yml` minden `main` ágra történő push után telepíti a `docs/` mappát. Egyszeri beállítás: **Settings → Pages → Build and deployment → Source: GitHub Actions**. (Ingyenes fióknál a Pages-hez a repository-nak nyilvánosnak kell lennie.)

## Ütemterv

- [x] Repository és PDF-letöltő publikálása (titok- és kulcsellenőrzéssel)
- [x] Teljes oldalas magyar OCR (`v1`) + párhuzamos nagy felbontású és AI-lektorált szövegkiadás (`v2`, 90 képi oldalrekonstrukcióval)
- [x] Strukturált kinyerés: témák, előterjesztők, döntéstípusok, időtartam, jelenlét, helyettesítések, meghívottak, adófizetői bérköltség, határidők, zárt `2000/3000-es` határozatok, *„Napirend előtt”* szóbeli blokkok, költségvetési milliárdok, „Ki kicsoda” névtár (116 fő), magyar települések (88 db) és külföldi országok (44 db)
- [x] 19 R `ggplot2` + `viridis` diagram a weboldalon (+ v2 OCR-minőségi ábra)
- [x] GitHub Pages weboldal magyarázó szövegekkel, interaktív táblázatokkal és keresővel
- [x] MCP szerver (`mcp_server/` – 15 lekérdező tool), amelyen keresztül AI-eszközök lekérdezhetik a feldolgozott adatokat (`data/kormanyulesek.sqlite` + `data/kormanyulesek_v2.sqlite`)
- [ ] Újabb évek feldolgozása a közzétételüket követően

## Adatforrás

A dokumentumok forrása Magyarország Kormányának hivatalos honlapja (`kormany.hu`); a gyűjtőoldalak listája a [`letolto_program/sources.json`](letolto_program/sources.json), az egyes PDF-ek URL-jei a [`data/manifest.json`](data/manifest.json), a kormányzati javadalmazási adatok pedig a [`data/orban_kormany_javadalmazas_2010_2026.json`](data/orban_kormany_javadalmazas_2010_2026.json) fájlban találhatók.
