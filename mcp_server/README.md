# Kormányülés-elemző MCP Szerver (`2010–2012`)

Ez a mappa egy **Model Context Protocol (MCP)** szervert tartalmaz, amelyen keresztül bármely MCP-kompatibilis AI-asszisztens (**Claude Desktop, Claude Code, Cursor, VS Code Copilot, Antigravity, Windsurf** stb.) közvetlenül lekérdezheti a feldolgozott 2010–2012. évi magyar kormányülési adatbázist (`data/kormanyulesek.sqlite`).

## Mit tud a szerver? (15 MCP Tool + 2 Resource)

| MCP Tool neve | Mit csinál? |
| :--- | :--- |
| `overview_summary` | Teljes áttekintés a korpuszról (126 ülés, 1 041 oldal, 2 885 téma, éves bérköltségek, leghosszabb/legrövidebb ülés, 33 SQL tábla). |
| `search_meetings_fulltext` | Teljes szöveges **SQLite FTS5** (+ ékezetfüggetlen tartalék) keresés az eredeti (`v1`) OCR-szövegben. |
| `search_meetings_v2_corrected` | Teljes szöveges **SQLite FTS5** keresés a párhuzamos, nagy felbontású (`185–200 DPI`) és **AI-lektorált (`v2`)** szövegváltozatban (`data/kormanyulesek_v2.sqlite` – javított nevekkel és 90 szkenről újraolvasott vízjeles oldallal). |
| `get_meeting_details` | Egy konkrét kormányülés (`1..126` sorszám vagy `YYYY-MM-DD` dátum) összes adata: óra-perces idősáv, jelenléti ív, helyettesítések, bérköltség, előterjesztések és opcionálisan a teljes szöveg. |
| `query_cabinet_member_stats` | Kormánytagok (személy és tisztség szerint) egyéni/közös előterjesztései, jelenléti %-a, részidős távozásai, hiányzásai és ülésezési bérköltsége. |
| `query_substitutions` | Miniszterhelyettesítések: kit, ki, hányszor és pontosan mely dátumokon pótolt (teljes ülésen vagy ülés közbeni váltással). |
| `query_non_cabinet_participants` | Nem kormánytag résztvevők és meghívottak (államtitkárok, szóvivők, Schmitt Pál államfő, Simor András MNB-elnök, Tarlós István, biztosok stb.). |
| `query_taxpayer_costs` | Adófizetői bérköltség évenként, miniszterenként és a legdrágább/legolcsóbb ülések szerint (Ksztv. szorzók, képviselői alapdíj-halmozás, +27% TB/szocho és 2026-os bérösszevetés). |
| `get_extremes_and_recurring_issues` | Rekordok, a 19 legtöbbször visszatérő kulcsügy, tárcánkénti visszadobási/levételi ráták és a hétvégi rendkívüli ülések. |
| `query_deadlines_and_urgency` | Határidő-szigor (`Határidő: azonnal` vs. egyhetes és naptári határidők, átfutási napok mediánja) felelős tárcánként és kategóriánként. |
| `query_closed_decisions_and_instruments` | Jogforrási szerkezet (Magyar Közlöny vs. belső döntések) és a 29 zárt (`2000-es` / `3000-es`) vagy minősített/nemzetbiztonsági ügy katalógusa. |
| `query_preagenda_briefings` | *„Napirend előtt”* elhangzó írásos előterjesztés nélküli szóbeli tájékoztatók (69/126 ülés, 166 megszólalás) felszólaló, téma vagy év szerint. |
| `query_budget_allocations` | A jegyzőkönyvekben szereplő forintösszegek (`millió Ft`, `milliárd Ft`) tárcánként, szakterületenként és konkrét tételek szerint. |
| `query_who_is_who_places_and_countries` | „Ki kicsoda” prozopográfiai adattár (116 személy pontos tisztséggel), magyarországi települések/megyék GPS-koordinátákkal (88 település) és külföldi országok (44 ország) lekérdezése. |
| `run_readonly_sql` | Csak olvasható (`mode=ro`, `query_only=ON`) egyedi `SELECT` lekérdezés közvetlenül a `data/kormanyulesek.sqlite` adatbázison (`NORM_HU()` ékezetfüggetlen SQL-függvénnyel). |

## Gyors indítás és telepítés

A szerver **kétféleképpen** is futtatható:
1. **Zéró függőséggel (csak Python 3.10+ szabványos könyvtárakkal!):** ha nincs telepítve az `mcp` csomag, `stdio` módban automatikusan a beépített JSON-RPC 2.0 MCP motorra vált, így egyetlen `python3` paranccsal azonnal működik!
2. **Hivatalos `mcp` SDK-val** (ajánlott, ha SSE / Streamable HTTP módot is szeretnél):

```bash
pip install -r mcp_server/requirements.txt
```

Önellenőrzés (self-test):

```bash
python3 mcp_server/kormanyules_mcp_server.py --self-test
```

Streamable HTTP szerver indítása (pl. távoli vagy webes MCP-kliensekhez):

```bash
python3 mcp_server/kormanyules_mcp_server.py --transport streamable-http --port 8765
```

## Beállítás AI-kliensekben (`claude_desktop_config.json` / Cursor / VS Code)

Illeszd be az alábbi blokkot az MCP-kliens konfigurációjába (az elérési utat a saját klónozott mappádra cserélve):

```json
{
  "mcpServers": {
    "kormanyules-elemzo": {
      "command": "python3",
      "args": [
        "/abszolut/eleresi/ut/kormanyules-elemzo/mcp_server/kormanyules_mcp_server.py"
      ]
    }
  }
}
```

## Példakérdések az AI-asszisztensnek a csatlakoztatás után

- *„Mely kormányüléseken tárgyalták a Malév helyzetét, és melyik miniszter volt az előterjesztő?”*
- *„Hányszor és pontosan mely napokon helyettesítette Németh Zsolt vagy Győri Enikő Martonyi Jánost?”*
- *„Mely napirendi pontokhoz hívták meg Simor András jegybankelnököt vagy Tarlós István főpolgármestert?”*
- *„Mennyibe került a 2012. július 4–5-i maratoni kormányülés, és miről döntöttek rajta?”*
