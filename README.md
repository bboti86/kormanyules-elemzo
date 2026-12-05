# Kormányülés-elemző · 2010–2012

A nemrég nyilvánosságra hozott magyar **kormányülési összefoglalók** (második Orbán-kormány, 2010. május – 2012. december) letöltését, teljes szöveges OCR-feldolgozását, statisztikai elemzését és vizualizációját tartalmazó projekt.

Az eredmény egy **GitHub Pages**-en közzétehető, magyarázó szövegekkel összekötött adatújságírói weboldal (`docs/`), amely 9 darab R (`ggplot2` + `viridis`) diagramon és egy interaktív ülés-keresőn keresztül mutatja be, mikor, milyen hosszan, kiknek az előterjesztésében és miről tárgyalt a Kormány.

## Az adatállomány számokban

| Mutató | Érték |
| :--- | ---: |
| Közzétett kormányülések | **126** (2010: 31 · 2011: 48 · 2012: 47) |
| Időszak | 2010. május 31. – 2012. december 19. |
| PDF-oldalak összesen | 1 110 (ebből 1 041 érdemi, 69 üres hátoldal) |
| OCR-rel kinyert szöveg | ~2,01 millió karakter |
| Tárgyalt napirendi témák és alpontok | 2 885 |
| Strukturált napirendi blokkok (döntéstípussal) | 2 508 |
| Miniszteri előterjesztések | 2 614 (2 323 egyéni + 291 közös) |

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
| V. Adatböngésző | – | Ékezetfüggetlen kereső mind a 126 ülés napirendi pontjai között, linkkel az eredeti PDF-re |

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
│   ├── extract_topics.py            #   ülésenkénti témaszám
│   ├── extract_presenters.py        #   előterjesztők (személy + tisztség, egyéni/közös)
│   ├── extract_deep_analytics.py    #   szakterület, döntéstípus, időtartam, jelenlét, kulcsügyek
│   ├── build_sqlite_db.py           #   SQLite + FTS5 teljes szöveges adatbázis
│   ├── build_web_data.py            #   ábrák és kereső-adatok másolása a docs/ alá
│   ├── plot_idovonal_ggplot.R       #   1. ábra
│   ├── plot_kormanytagok_ggplot.R   #   3–4. ábra
│   ├── plot_deep_analytics_ggplot.R #   2., 5–9. ábra
│   ├── *.png / *.svg / *.csv        #   generált ábrák és statisztikai táblák
│   └── README.md
├── data/                            # Feldolgozott adattermékek
│   ├── kormanyulesek_2010_2012_full_ocr.json.gz  # teljes OCR-korpusz oldalanként
│   ├── structured_meetings_2010_2012.json        # strukturált ülés- és napirendi adatok
│   ├── kormanyulesek.sqlite                      # SQLite FTS5 adatbázis (kereséshez, MCP-hez)
│   └── manifest.json                             # forrás-PDF-ek listája és URL-jei
├── docs/                            # GitHub Pages weboldal
│   ├── index.html · index.css · app.js
│   ├── assets/                      #   ábrák (PNG/SVG) és CSV-k
│   └── data/meetings_explorer.json  #   az adatböngésző adatai
└── .github/workflows/pages.yml      # automatikus Pages-telepítés a main ágról
```

> **Megjegyzés:** A nyers, szkennelt PDF-ek méretük miatt nem kerülnek a repository-ba (`.gitignore`), a letöltő programmal bármikor reprodukálhatóan letölthetők.

## A teljes feldolgozás reprodukálása

**Függőségek:** Python 3.10+ (`pymupdf`, `numpy`, `pillow`, `pypdf`), `tesseract-ocr` + `tesseract-ocr-hun`, R 4.x (`ggplot2`, `viridis`, `dplyr`, `tidyr`, `patchwork`, `ggbeeswarm`, `ggrepel`, `ragg`, `svglite`).

```bash
# 1. PDF-ek letöltése és évenkénti összefűzése (letoltott_pdfek/)
python3 letolto_program/kormanyulesek_letolto.py
python3 letolto_program/evszam_osszeallito.py

# 2. Teljes oldalas magyar OCR (több óra; megszakítás után folytatható)
python3 elemzes/full_ocr_pipeline.py

# 3. Strukturált kinyerés és adatbázis
python3 -m elemzes.extract_topics
python3 -m elemzes.extract_presenters
python3 -m elemzes.extract_deep_analytics
python3 -m elemzes.build_sqlite_db

# 4. R-diagramok
Rscript elemzes/plot_idovonal_ggplot.R
Rscript elemzes/plot_kormanytagok_ggplot.R
Rscript elemzes/plot_deep_analytics_ggplot.R

# 5. Weboldal-adatok frissítése és helyi előnézet
python3 -m elemzes.build_web_data
python3 -m http.server 8080 --directory docs
```

Részletek: [`letolto_program/README.md`](letolto_program/README.md) és [`elemzes/README.md`](elemzes/README.md).

## Közzététel GitHub Pages-en

A `.github/workflows/pages.yml` minden `main` ágra történő push után telepíti a `docs/` mappát. Egyszeri beállítás: **Settings → Pages → Build and deployment → Source: GitHub Actions**. (Ingyenes fióknál a Pages-hez a repository-nak nyilvánosnak kell lennie.)

## Módszertani megjegyzések és korlátok

- A forrásdokumentumok szöveges réteg nélküli szkennelt képek átlós *„NEM NYILVÁNOS”* pecséttel; ezt szürkeárnyalatos kontrasztnyújtással szűrjük ki az OCR előtt. Az OCR-hibák miatt egyes számok kis mértékben eltérhetnek a kézi számlálástól.
- A témák szakterületi besorolása és a döntéstípusok azonosítása kulcsszó- és mintaillesztésen alapul, nem kézi kódoláson.
- Az összefoglalók nem szó szerinti jegyzőkönyvek: a kormányülésen kívül (Országgyűlésben, egyéni képviselői indítvánnyal) eldőlt ügyek alulreprezentáltak.

## Ütemterv

- [x] Repository és PDF-letöltő publikálása (titok- és kulcsellenőrzéssel)
- [x] Teljes oldalas magyar OCR mind az 1 041 érdemi oldalra
- [x] Strukturált kinyerés: témák, előterjesztők, döntéstípusok, időtartam, jelenlét, kulcsügyek
- [x] 9 R `ggplot2` + `viridis` diagram
- [x] GitHub Pages weboldal magyarázó szövegekkel és interaktív keresővel
- [ ] MCP szerver, amelyen keresztül AI-eszközök lekérdezhetik a feldolgozott adatokat (`data/kormanyulesek.sqlite`)
- [ ] Újabb évek feldolgozása a közzétételüket követően

## Adatforrás

A dokumentumok forrása Magyarország Kormányának hivatalos honlapja (`kormany.hu`); a gyűjtőoldalak listája a [`letolto_program/sources.json`](letolto_program/sources.json), az egyes PDF-ek URL-jei a [`data/manifest.json`](data/manifest.json) fájlban találhatók.
