# Elemzési és vizualizációs szkriptek (`elemzes/`)

Ez a mappa tartalmazza a letöltött kormányülési PDF-ek szövegkinyerését (OCR), strukturált feldolgozását és az **R (`ggplot2` + `viridis`)** diagramok előállítását végző szkripteket.

## Szkriptek áttekintése

1. **`full_ocr_pipeline.py`**
   - Teljes oldalas magyar nyelvű **Tesseract OCR** mind a 126 kormányülés (2010–2012) érdemi oldalaira.
   - Sima szürkeárnyalatos kontrasztnyújtással elhalványítja az átlós *„NEM NYILVÁNOS”* vízjelet, és tömörített JSON korpuszt ment (`data/kormanyulesek_2010_2012_full_ocr.json.gz`).
2. **`extract_topics.py`**
   - Kinyeri az ülésenként tárgyalt napirendi pontok és alpontok számát (`kormanyulesek_2010_2012_temak.csv`).
3. **`extract_presenters.py`**
   - Feldolgozza az összes `Előterjesztő:` sort, feloldja a pontos **személy + tisztség** párosokat a kormánytagok hivatali ideje alapján (pl. minisztercserék kezelése), és különválasztja az **egyéni** és a **társ-előterjesztett (közös)** témákat (`kormanytagok_ulesenkent.csv`, `kormanytagok_osszesito.csv`).
4. **`build_sqlite_db.py`**
   - Teljes szöveges keresőindexszel (**SQLite FTS5**) ellátott adatbázist épít (`data/kormanyulesek.sqlite`) a későbbi elemzésekhez és az MCP szerverhez.
5. **`plot_idovonal_ggplot.R`**
   - Három egymás alatti éves idővonal (2010, 2011, 2012) + szinkronizált Y-tengelyű `geom_violin` és `boxplot` eloszlás `viridis` színezéssel.
6. **`plot_kormanytagok_ggplot.R`**
   - Két `ggplot2` + `viridis` hőtérkép és összesítő sávdiagram kormánytagonként (személy és tisztség szerint):
     - `kormanytagok_egyeni_2010_2012.png` / `.svg` – csak az egyéni előterjesztések
     - `kormanytagok_osszes_2010_2012.png` / `.svg` – összes (egyéni + közös) előterjesztés
