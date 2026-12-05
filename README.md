# Kormányülés-elemző

A Magyarországon nyilvánosságra hozott kormányülési jegyzőkönyvek és összefoglalók letöltésére, strukturált feldolgozására és interaktív vizualizációjára szolgáló projekt.

A projekt célja egy **GitHub Pages** felületen megosztható interaktív elemző dashboard létrehozása, amely áttekinthető formában mutatja be a kormányülések témáit, időbeli alakulását, napirendi pontjait és kulcsszavait.

## Jelenlegi adatállomány

A hivatalos közzétételek alapján jelenleg feldolgozható időszak (**2010–2012**, összesen **126 kormányülés**):

| Év | Kormányülések száma | Időszak |
| :--- | :---: | :--- |
| **2010** | 31 | 2010. május 31. – 2010. december 22. |
| **2011** | 48 | 2011. január – 2011. december |
| **2012** | 47 | 2012. január – 2012. december 19. |

Újabb évek nyilvánosságra hozatalakor a letöltő konfigurációja (`letolto_program/sources.json`) egyetlen paranccsal bővíthető.

## Repository felépítése

```text
kormanyules-elemzo/
├── letolto_program/               # PDF-letöltő és rendszerező segédprogramok
│   ├── kormanyulesek_letolto.py   # Külső függőség nélküli PDF-letöltő és katalogizáló
│   ├── evszam_osszeallito.py      # Évenkénti könyvjelzőzött PDF-összefűző (pypdf)
│   ├── gdrive_feltolto.py         # Google Drive szinkronizáló szkript
│   ├── sources.json               # Forrásoldalak (kormany.hu) listája
│   └── README.md                  # Részletes útmutató a letöltőhöz
├── .gitignore
└── README.md
```

> **Megjegyzés:** A letöltött nyers PDF-dokumentumok méretük miatt nem kerülnek be a Git repository-ba (`.gitignore` kizárja őket), bármikor reprodukálhatóan letölthetők a letöltő programmal.

## A letöltő program gyors használata

A `kormanyulesek_letolto.py` kizárólag a Python 3 szabványos könyvtárait használja, így külön csomagtelepítés nélkül futtatható.

Előnézet letöltés nélkül (`--dry-run`):

```bash
python3 letolto_program/kormanyulesek_letolto.py --dry-run
```

Összes elérhető jegyzőkönyv / összefoglaló letöltése és katalogizálása (`jegyzek.csv` és `manifest.json` generálásával):

```bash
python3 letolto_program/kormanyulesek_letolto.py
```

Újabb év forrásoldalának hozzáadása:

```bash
python3 letolto_program/kormanyulesek_letolto.py --add-url https://kormany.hu/kormanyulesek2013
```

További részletek és kapcsolók a [`letolto_program/README.md`](letolto_program/README.md) leírásban találhatók.

## Ütemterv (Roadmap)

- [x] Repository alapbeállítása és a PDF-letöltő keretrendszer publikálása
- [ ] Szövegkinyerési és tisztítási (ETL) pipeline készítése a letöltött PDF-ekhez
- [ ] Tartalmi, statisztikai és tematikus elemzések előállítása (JSON adatfájlok a frontendhez)
- [ ] Interaktív vizualizációs dashboard fejlesztése és publikálása GitHub Pages-en

## Adatforrás

A dokumentumok forrása Magyarország Kormányának hivatalos honlapja (`kormany.hu`), a pontos gyűjtőoldalak listáját a [`letolto_program/sources.json`](letolto_program/sources.json) tartalmazza.
