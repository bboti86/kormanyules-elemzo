# Kormányülés-elemző · 2010–2012

A nemrég nyilvánosságra hozott magyar **kormányülési összefoglalók** (második Orbán-kormány, 2010. május – 2012. december) letöltését, teljes szöveges OCR-feldolgozását, statisztikai elemzését, vizualizációját és **AI/MCP-szerveres lekérdezhetőségét** tartalmazó projekt.

Az eredmény egy **GitHub Pages**-en közzétehető, magyarázó szövegekkel összekötött adatújságírói weboldal (`docs/`), amely **17 darab R (`ggplot2` + `viridis`) diagramon** és egy interaktív ülés-keresőn keresztül mutatja be, mikor, milyen hosszan, kiknek az előterjesztésében, kiknek a helyettesítésével, milyen határidőkkel, milyen zárt (`2000/3000-es`) határozatokkal, miről és mennyi adófizetői bérköltséggel tárgyalt a Kormány – kiegészítve egy **MCP szerverrel** (`mcp_server/`), amelyen keresztül AI-eszközök közvetlenül lekérdezhetik a teljes adatbázist.

## Az adatállomány számokban

| Mutató | Érték |
| :--- | ---: |
| Közzétett kormányülések | **126** (2010: 31 · 2011: 48 · 2012: 47) |
| Időszak | 2010. május 31. – 2012. december 19. |
| PDF-oldalak összesen | 1 110 (ebből 1 041 érdemi, 69 üres hátoldal) |
| OCR-rel kinyert szöveg | ~2,01 millió karakter + 200 DPI címlapi jelenléti OCR |
| Tárgyalt napirendi témák és alpontok | 2 885 |
| Strukturált napirendi blokkok (döntéstípussal) | 2 508 |
| Miniszteri előterjesztések | 2 614 (2 323 egyéni + 291 közös) |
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
| VII. Adatböngésző | – | Ékezetfüggetlen kereső mind a 126 ülés napirendi pontjai, idősávjai és bérköltsége között, linkkel az eredeti PDF-re |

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
│   ├── full_ocr_pipeline.py         #   vízjel-szűrés + Tesseract (hun) OCR
│   ├── cover_hires_ocr.py           #   200 DPI második OCR a 126 címlap jelenléti ívére
│   ├── extract_topics.py            #   ülésenkénti témaszám
│   ├── extract_presenters.py        #   előterjesztők (személy + tisztség, egyéni/közös)
│   ├── extract_deep_analytics.py    #   szakterület, döntéstípus, időtartam, jelenlét, kulcsügyek
│   ├── extract_extremes_and_costs.py #  rekordok, helyettesítések, meghívottak és bérköltségek
│   ├── extract_four_extras.py       #   határidők, zárt 2000/3000-es határozatok, napirend előtt, milliárdok
│   ├── hires_ocr_v2_pipeline.py     #   párhuzamos v2 nagy felbontású (185–200 DPI + Gauss) OCR
│   ├── build_ai_corrected_v2.py     #   párhuzamos v2 AI-lektorált korpusz és kormanyulesek_v2.sqlite építő
│   ├── build_sqlite_db.py           #   SQLite + FTS5 teljes szöveges és analitikai adatbázis (29 tábla)
│   ├── build_web_data.py            #   ábrák és kereső-adatok másolása a docs/ alá
│   ├── plot_idovonal_ggplot.R       #   1. ábra
│   ├── plot_kormanytagok_ggplot.R   #   3–4. ábra
│   ├── plot_deep_analytics_ggplot.R #   2., 5–9. ábra
│   ├── plot_extremes_and_costs_ggplot.R # 10–13. ábra
│   ├── plot_four_extras_ggplot.R    #   14–17. ábra
│   ├── plot_ocr_v2_comparison_ggplot.R  # v1 vs. v2 OCR minőség-összevető ábra
│   ├── *.png / *.svg / *.csv        #   generált ábrák és statisztikai táblák
│   └── README.md
├── mcp_server/                      # AI / Model Context Protocol (MCP) szerver
│   ├── kormanyules_mcp_server.py    #   14 lekérdező tool + 2 resource (v1 + párhuzamos v2 keresés)
│   ├── requirements.txt
│   └── README.md
├── data/                            # Feldolgozott adattermékek (v1 érintetlen + párhuzamos v2 kiadás)
│   ├── kormanyulesek_2010_2012_full_ocr.json.gz       # v1: eredeti (98 DPI) teljes OCR-korpusz
│   ├── kormanyulesek_2010_2012_hires_ocr_v2.json.gz   # v2 nyers: 185–200 DPI + Gauss-pecsétszűrt OCR
│   ├── kormanyulesek_2010_2012_ai_javitott_v2.json.gz # v2 AI-javított: 90 képi oldalrekonstrukció + 2 640 javítás
│   ├── ai_visual_and_lexical_patches_v2.json          # tételes AI-lektori szabálykészlet és képi oldalátiratok
│   ├── ocr_javitasi_naplo_v2.json                     # v1 -> v2 változásnapló és statisztika
│   ├── cover_hires_ocr.json                           # 200 DPI címlapi OCR-korpusz
│   ├── structured_meetings_2010_2012.json             # strukturált ülés- és napirendi adatok (v1)
│   ├── orban_kormany_javadalmazas_2010_2026.json      # törvényi illetmények és KSH átlagbérek (2010–2026)
│   ├── kormanyulesek.sqlite                           # v1 SQLite FTS5 adatbázis
│   ├── kormanyulesek_v2.sqlite                        # v2 AI-javított SQLite FTS5 adatbázis
│   └── manifest.json                                  # forrás-PDF-ek listája és URL-jei
├── docs/                            # GitHub Pages weboldal
│   ├── index.html · index.css · app.js
│   ├── assets/                      #   17 ábra (PNG/SVG) és összes CSV adattábla
│   └── data/                        #   meetings_explorer.json, extremes_summary.json, extras_summary.json
└── .github/workflows/pages.yml      # automatikus Pages-telepítés a main ágról
```

> **Megjegyzés:** A nyers, szkennelt PDF-ek méretük miatt nem kerülnek a repository-ba (`.gitignore`), a letöltő programmal bármikor reprodukálhatóan letölthetők.

## MCP szerver gyors indítása (AI-asszisztensekhez)

Az `mcp_server/kormanyules_mcp_server.py` külső függőség nélkül (`stdio` módban) vagy a hivatalos `mcp` csomaggal (`stdio` / `sse` / `streamable-http`) egyaránt futtatható:

```bash
# Gyors önellenőrzés (mind a 13 MCP eszköz tesztelése)
python3 mcp_server/kormanyules_mcp_server.py --self-test

# Csatlakoztatási útmutató (Claude Desktop, Cursor, VS Code, Antigravity):
# lásd: mcp_server/README.md
```

## A teljes feldolgozás reprodukálása

```bash
# 1. PDF-ek letöltése és évenkénti összefűzése (letoltott_pdfek/)
python3 letolto_program/kormanyulesek_letolto.py
python3 letolto_program/evszam_osszeallito.py

# 2. Teljes oldalas magyar OCR + 200 DPI címlap-OCR (megszakítás után folytatható)
python3 elemzes/full_ocr_pipeline.py
python3 elemzes/cover_hires_ocr.py

# 3. Strukturált kinyerés és SQLite FTS5 adatbázis
python3 -m elemzes.extract_topics
python3 -m elemzes.extract_presenters
python3 -m elemzes.extract_deep_analytics
python3 -m elemzes.extract_extremes_and_costs
python3 -m elemzes.extract_four_extras
python3 -m elemzes.build_sqlite_db

# 4. R-diagramok (1–17. ábra)
Rscript elemzes/plot_idovonal_ggplot.R
Rscript elemzes/plot_kormanytagok_ggplot.R
Rscript elemzes/plot_deep_analytics_ggplot.R
Rscript elemzes/plot_extremes_and_costs_ggplot.R
Rscript elemzes/plot_four_extras_ggplot.R

# 5. Weboldal-adatok frissítése és helyi előnézet
python3 -m elemzes.build_web_data
python3 -m http.server 8080 --directory docs
```

Részletek: [`letolto_program/README.md`](letolto_program/README.md), [`elemzes/README.md`](elemzes/README.md) és [`mcp_server/README.md`](mcp_server/README.md).

## Közzététel GitHub Pages-en

A `.github/workflows/pages.yml` minden `main` ágra történő push után telepíti a `docs/` mappát. Egyszeri beállítás: **Settings → Pages → Build and deployment → Source: GitHub Actions**. (Ingyenes fióknál a Pages-hez a repository-nak nyilvánosnak kell lennie.)

## Ütemterv

- [x] Repository és PDF-letöltő publikálása (titok- és kulcsellenőrzéssel)
- [x] Teljes oldalas magyar OCR mind az 1 041 érdemi oldalra + 200 DPI címlapi jelenléti OCR
- [x] Strukturált kinyerés: témák, előterjesztők, döntéstípusok, időtartam, jelenlét, helyettesítések, meghívottak, adófizetői bérköltség, határidők, zárt `2000/3000-es` határozatok, *„Napirend előtt”* szóbeli blokkok és költségvetési milliárdok
- [x] 17 R `ggplot2` + `viridis` diagram
- [x] GitHub Pages weboldal magyarázó szövegekkel és interaktív keresővel
- [x] MCP szerver (`mcp_server/` – 13 lekérdező tool), amelyen keresztül AI-eszközök lekérdezhetik a feldolgozott adatokat (`data/kormanyulesek.sqlite`)
- [ ] Újabb évek feldolgozása a közzétételüket követően

## Adatforrás

A dokumentumok forrása Magyarország Kormányának hivatalos honlapja (`kormany.hu`); a gyűjtőoldalak listája a [`letolto_program/sources.json`](letolto_program/sources.json), az egyes PDF-ek URL-jei a [`data/manifest.json`](data/manifest.json), a kormányzati javadalmazási adatok pedig a [`data/orban_kormany_javadalmazas_2010_2026.json`](data/orban_kormany_javadalmazas_2010_2026.json) fájlban találhatók.
