# Kormányülések összefoglalói – PDF letöltő

Egyszerű, külső függőség nélküli Python 3 alkalmazás, amely letölti a `kormany.hu` oldalakon közzétett kormányülési összefoglaló PDF-eket, évszám szerinti mappákba (`2010/`, `2011/`, `2012/`, ...) rendezi őket, és beszédes, dátum szerinti fájlneveket ad nekik (pl. `2010/2010-05-31_kormanyules.pdf`).

## Használat

Alapértelmezett letöltés (a `sources.json` fájlban szereplő összes oldalról):

```bash
python3 kormanyulesek_letolto.py
```

A már letöltött, érvényes PDF fájlokat a program automatikusan átugorja, így későbbi újrafuttatáskor csak az újonnan megjelent dokumentumokat tölti le.

## Újabb évek / URL-ek hozzáadása később (pl. 2013, 2014)

Amikor megjelennek újabb összefoglaló oldalak, egyetlen paranccsal hozzáadhatod őket a `sources.json` konfigurációhoz és rögtön le is töltheted a PDF-eket:

```bash
python3 kormanyulesek_letolto.py --add-url https://kormany.hu/kormanyulesek2013
```

Vagy közvetlenül a `sources.json` fájlba is beírhatod az új linket:

```json
{
  "urls": [
    "https://kormany.hu/nyilvanossagra-hozzuk-az-orban-kormanyok-uleseinek-osszefoglaloit",
    "https://kormany.hu/kormanyulesek2011",
    "https://kormany.hu/kormanyulesek2012",
    "https://kormany.hu/kormanyulesek2013"
  ]
}
```

## Hasznos kapcsolók

- `--dry-run`: Csak kilistázza a talált PDF-eket és a generált fájlneveket letöltés nélkül.
- `--out-dir MAPPA`: Egyedi célmappa megadása (alapértelmezett: `./letoltott_pdfek`).
- `--url URL`: Csak az adott oldal letöltése a `sources.json` módosítása nélkül.
- `--workers N`: Párhuzamos letöltési szálak száma (alapértelmezett: `6`).

Letöltés után a célmappában automatikusan elkészül egy Excelben / Google Táblázatokban is megnyitható `jegyzek.csv` és egy `manifest.json` katalógus az összes dokumentum dátumával, eredeti címével és forráslinkjével.

## Évenkénti összefűzés egyetlen PDF-be

Az `evszam_osszeallito.py` minden év mappájából készít egyetlen közös, kattintható tartalomjegyzékkel (PDF könyvjelzőkkel) ellátott dokumentumot (`2010_osszes_kormanyules.pdf`, `2011_osszes_kormanyules.pdf`, `2012_osszes_kormanyules.pdf`):

```bash
pip install pypdf
python3 evszam_osszeallito.py
```

## Szinkronizálás Google Drive-ra

A `gdrive_feltolto.py` segédprogram a helyileg letöltött mappastruktúrát (`2010/`, `2011/`, `2012/`, ..., az évenként összefűzött PDF-eket, valamint a `jegyzek.csv` és `manifest.json` katalógusokat) feltölti a Google Drive `Kormányülések összefoglalói` mappájába, kihagyva a már korábban feltöltött fájlokat:

```bash
python3 gdrive_feltolto.py
```

