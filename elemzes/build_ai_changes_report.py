"""AI-javítás hatásának kimutatása: sima OCR (v1) vs. AI-feljavított OCR (v2).

A szkript csak OLVASSA a már legenerált v1 és v2 kimeneteket (a v1 adatokat
nem módosítja), és ezekből készít összevetést:

  * docs/data_v2/ai_changes_summary.json  – a weboldal "Mit változtatott az
    AI-javítás?" szekciójának adatforrása
  * elemzes/v2/stat_v2_valtozasok_kpi.csv, ..._kormanytagok.csv,
    ..._temakorok.csv, ..._szemelyek.csv, ..._helyek.csv – az R-ábrához és
    letöltéshez

Futtatás:  python3 -m elemzes.build_ai_changes_report
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
E1 = ROOT / "elemzes"
E2 = ROOT / "elemzes" / "v2"
D1 = ROOT / "docs" / "data"
D2 = ROOT / "docs" / "data_v2"
LOG = ROOT / "data" / "ocr_javitasi_naplo_v2.json"

CATEGORY_LABELS = {
    "szemelynev": "Személynév",
    "tisztseg_intezmeny": "Tisztség / intézmény",
    "vizjel_ai_oldal_olvasas": "Vízjel alatti / képi újraolvasás",
    "ocr_hiba": "OCR-betűhiba",
    "jogszabaly": "Jogszabályi hivatkozás",
}


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def read_json(path: Path):
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def kpi(label: str, group: str, v1, v2, unit: str = "") -> dict:
    delta = round(v2 - v1, 2) if isinstance(v1, float) or isinstance(v2, float) else v2 - v1
    pct = round((v2 - v1) / v1 * 100, 1) if v1 else None
    return {"group": group, "metric": label, "v1": v1, "v2": v2, "delta": delta,
            "delta_pct": pct, "unit": unit}


def sum_col(rows, col):
    return sum(int(float(r[col] or 0)) for r in rows)


def main() -> None:
    # ---------------------------------------------------------------- források
    m1, m2 = read_json(D1 / "meetings_explorer.json"), read_json(D2 / "meetings_explorer.json")
    w1, w2 = read_json(D1 / "who_is_who.json"), read_json(D2 / "who_is_who.json")
    p1, p2 = read_json(D1 / "hungary_places.json"), read_json(D2 / "hungary_places.json")
    c1, c2 = read_json(D1 / "foreign_countries.json"), read_json(D2 / "foreign_countries.json")
    x1, x2 = read_json(D1 / "extras_summary.json"), read_json(D2 / "extras_summary.json")
    k1, k2 = read_csv(E1 / "kormanytagok_osszesito.csv"), read_csv(E2 / "kormanytagok_osszesito.csv")
    t1, t2 = read_csv(E1 / "kormanyulesek_2010_2012_temak.csv"), read_csv(E2 / "kormanyulesek_2010_2012_temak.csv")
    log = read_json(LOG)

    # ----------------------------------------------------------- KPI-különbség
    solo1, solo2 = sum_col(k1, "solo_total"), sum_col(k2, "solo_total")
    all1, all2 = sum_col(k1, "all_total"), sum_col(k2, "all_total")
    pa1, pa2 = x1["pre_agenda"], x2["pre_agenda"]
    bm1, bm2 = x1["budget_mentions"], x2["budget_mentions"]
    dl1, dl2 = x1["deadlines"], x2["deadlines"]

    kpis = [
        kpi("Tárgyalt napirendi téma és alpont", "Napirend", sum_col(t1, "topics_count"), sum_col(t2, "topics_count")),
        kpi("Strukturált napirendi blokk", "Napirend", sum(len(m["items"]) for m in m1), sum(len(m["items"]) for m in m2)),
        kpi("Előterjesztő-említés (napirendi pont szinten)", "Napirend", sum_col(t1, "eloterjeszto_mentions"), sum_col(t2, "eloterjeszto_mentions")),
        kpi("Egyéni miniszteri előterjesztés", "Kormánytagok", solo1, solo2),
        kpi("Kormánytag-szerep összesen (egyéni + közös)", "Kormánytagok", all1, all2),
        kpi("Felismert személy (Ki kicsoda)", "Entitások", len(w1), len(w2)),
        kpi("Hazai település", "Entitások", len(p1["places"]), len(p2["places"])),
        kpi("Hazai település-említés", "Entitások", sum(p["mentions_count"] for p in p1["places"]), sum(p["mentions_count"] for p in p2["places"])),
        kpi("Külföldi ország", "Entitások", len(c1), len(c2)),
        kpi("Külföldi ország-említés", "Entitások", sum(c["mentions_count"] for c in c1), sum(c["mentions_count"] for c in c2)),
        kpi("Explicit határidő", "Kulisszák", dl1["total_explicit_deadlines"], dl2["total_explicit_deadlines"]),
        kpi("Ülés napirend előtti résszel", "Kulisszák", pa1["meetings_with_preagenda"], pa2["meetings_with_preagenda"]),
        kpi("Napirend előtti megszólalás", "Kulisszák", pa1["total_interventions"], pa2["total_interventions"]),
        kpi("Pénzösszeggel számszerűsített napirendi pont", "Kulisszák", bm1["monetized_agenda_items"], bm2["monetized_agenda_items"]),
        kpi("Operatív (≤100 Mrd) tételek összege", "Kulisszák", float(bm1["operational_sum_bn_huf"]), float(bm2["operational_sum_bn_huf"]), "Mrd Ft"),
    ]

    # ------------------------------------------------------- évenkénti témák
    def per_year(rows):
        acc = defaultdict(int)
        for r in rows:
            acc[r["year"]] += int(r["topics_count"])
        return acc

    y1, y2 = per_year(t1), per_year(t2)
    years = [{"year": int(y), "v1": y1.get(y, 0), "v2": y2.get(y, 0), "delta": y2.get(y, 0) - y1.get(y, 0)}
             for y in sorted(set(y1) | set(y2))]

    # ------------------------------------------------- ülésenkénti témaszám
    tm1 = {r["date_label"]: int(r["topics_count"]) for r in t1}
    meetings_delta = []
    for r in t2:
        a, b = tm1.get(r["date_label"], 0), int(r["topics_count"])
        if a != b:
            meetings_delta.append({"date_label": r["date_label"], "v1": a, "v2": b, "delta": b - a})
    meetings_delta.sort(key=lambda r: (-abs(r["delta"]), r["date_label"]))

    # --------------------------------------------- kormánytagonkénti eltérés
    km1 = {r["member_key"]: r for r in k1}
    members = []
    for r in k2:
        o = km1.get(r["member_key"])
        s1 = int(o["solo_total"]) if o else 0
        a1 = int(o["all_total"]) if o else 0
        s2, a2 = int(r["solo_total"]), int(r["all_total"])
        members.append({"person": r["person"], "office": r["office"], "solo_v1": s1, "solo_v2": s2,
                        "solo_delta": s2 - s1, "all_v1": a1, "all_v2": a2, "all_delta": a2 - a1})
    members.sort(key=lambda r: (-abs(r["all_delta"]), r["person"]))

    # ------------------------------------------------ szakterület / döntés
    def agg(path_name, key):
        out = defaultdict(lambda: [0, 0])
        for i, base in enumerate((E1, E2)):
            for r in read_csv(base / path_name):
                out[r[key]][i] += int(r["count"])
        rows = [{"label": k, "v1": v[0], "v2": v[1], "delta": v[1] - v[0]} for k, v in out.items()]
        rows.sort(key=lambda r: (-abs(r["delta"]), r["label"]))
        return rows

    domains = agg("stat_1a_temakorok.csv", "domain")
    decisions = agg("stat_1b_dontestipusok.csv", "decision_type")

    # ------------------------------------------------------ személyek eltérése
    wm1 = {p["person"]: p for p in w1}
    wm2 = {p["person"]: p for p in w2}
    new_people = [{"person": p["person"], "category": p.get("category", ""), "office": p.get("office", ""),
                   "meetings_count": p.get("meetings_count", 0), "notable_context": p.get("notable_context", "")}
                  for n, p in wm2.items() if n not in wm1]
    new_people.sort(key=lambda r: (-int(r["meetings_count"] or 0), r["person"]))
    lost_people = [{"person": p["person"], "office": p.get("office", ""), "meetings_count": p.get("meetings_count", 0)}
                   for n, p in wm1.items() if n not in wm2]
    changed_people = []
    for n in set(wm1) & set(wm2):
        a, b = int(wm1[n].get("meetings_count") or 0), int(wm2[n].get("meetings_count") or 0)
        if a != b:
            changed_people.append({"person": n, "office": wm2[n].get("office", ""), "v1": a, "v2": b, "delta": b - a})
    changed_people.sort(key=lambda r: (-abs(r["delta"]), r["person"]))

    # ------------------------------------------------ települések / országok
    def diff_entities(l1, l2, key, extra):
        a = {e[key]: e for e in l1}
        b = {e[key]: e for e in l2}
        rows = []
        for n in sorted(set(a) | set(b)):
            v1 = int(a[n]["mentions_count"]) if n in a else 0
            v2 = int(b[n]["mentions_count"]) if n in b else 0
            if v1 == v2:
                continue
            status = "új a v2-ben" if n not in a else ("kiszűrve a v2-ben" if n not in b else "említésszám változott")
            rows.append({"name": n, extra: (b.get(n) or a.get(n)).get(extra, ""), "v1": v1, "v2": v2,
                         "delta": v2 - v1, "status": status})
        rows.sort(key=lambda r: (-abs(r["delta"]), r["name"]))
        return rows

    places = diff_entities(p1["places"], p2["places"], "place", "county")
    countries = diff_entities(c1, c2, "country", "region")

    # ----------------------------------------------- OCR-minőség és minták
    q = read_csv(E1 / "stat_v2_ocr_javitasok_osszesito.csv")
    top_meetings = sorted(q, key=lambda r: -int(r["total_fixes_applied"]))[:15]
    top_meetings = [{"date_label": r["date_label"], "pages": int(r["pages_count"]),
                     "reconstructed_pages": int(r["visually_reconstructed_pages"]),
                     "v1_garbled": int(r["v1_garbled_lines"]), "v2_hires_garbled": int(r["v2_hires_garbled_lines"]),
                     "v2_ai_garbled": int(r["v2_ai_final_garbled_lines"]), "fixes": int(r["total_fixes_applied"])}
                    for r in top_meetings]
    year_fixes = defaultdict(lambda: {"fixes": 0, "v1_garbled": 0, "v2_ai_garbled": 0, "reconstructed_pages": 0})
    for r in q:
        d = year_fixes[int(r["year"])]
        d["fixes"] += int(r["total_fixes_applied"])
        d["v1_garbled"] += int(r["v1_garbled_lines"])
        d["v2_ai_garbled"] += int(r["v2_ai_final_garbled_lines"])
        d["reconstructed_pages"] += int(r["visually_reconstructed_pages"])
    year_fixes_rows = [{"year": y, **v} for y, v in sorted(year_fixes.items())]

    samples = []
    for s in log["sample_corrections"]:
        if (s.get("before_snippet") or "").strip() == (s.get("after_snippet") or "").strip():
            continue
        samples.append({"date_label": s["date_label"], "pdf_page": s["pdf_page"],
                        "category": CATEGORY_LABELS.get(s["category"], s["category"]),
                        "before": s["before_snippet"], "after": s["after_snippet"]})

    out = {
        "generated_by": "elemzes/build_ai_changes_report.py",
        "note": "A v1 (sima, 98 DPI OCR) adatok változatlanok; ez a kimutatás csak a két kiadás kimeneteit veti össze.",
        "ocr_quality": log["summary"],
        "ocr_categories": log["by_category"],
        "ocr_by_year": year_fixes_rows,
        "kpi_deltas": kpis,
        "topics_by_year": years,
        "meetings_topic_changes": {"count": len(meetings_delta), "top": meetings_delta[:20]},
        "members": members,
        "domains": domains,
        "decisions": decisions,
        "people": {"new_in_v2": new_people, "dropped_in_v2": lost_people, "meetings_changed": changed_people},
        "places": places,
        "countries": countries,
        "top_fixed_meetings": top_meetings,
        "sample_corrections": samples,
    }
    D2.mkdir(parents=True, exist_ok=True)
    (D2 / "ai_changes_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    write_csv(E2 / "stat_v2_valtozasok_kpi.csv", kpis)
    write_csv(E2 / "stat_v2_valtozasok_kormanytagok.csv", members)
    write_csv(E2 / "stat_v2_valtozasok_temakorok.csv", [dict(r, kind="szakterület") for r in domains]
              + [dict(r, kind="döntéstípus") for r in decisions])
    write_csv(E2 / "stat_v2_valtozasok_evek.csv", years)
    write_csv(E2 / "stat_v2_valtozasok_szemelyek.csv",
              [dict(r, status="új a v2-ben") for r in new_people] or [{"person": ""}])
    write_csv(E2 / "stat_v2_valtozasok_helyek.csv",
              [{"kind": "település", "name": r["name"], "area": r["county"], "v1": r["v1"], "v2": r["v2"],
                "delta": r["delta"], "status": r["status"]} for r in places]
              + [{"kind": "ország", "name": r["name"], "area": r["region"], "v1": r["v1"], "v2": r["v2"],
                  "delta": r["delta"], "status": r["status"]} for r in countries])

    print(f"KPI-k: {len(kpis)} | új személy: {len(new_people)} | kiesett: {len(lost_people)} | "
          f"ülésszám-változás: {len(changed_people)} | település-eltérés: {len(places)} | "
          f"ország-eltérés: {len(countries)} | ülés témaszám-eltérés: {len(meetings_delta)} | minta: {len(samples)}")
    for k in kpis:
        print(f"  {k['metric']}: {k['v1']} → {k['v2']} ({k['delta']:+})")


if __name__ == "__main__":
    main()
