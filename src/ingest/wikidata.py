"""Day 1 - download Nepal's local levels, districts and provinces from Wikidata.

Outputs (data/raw/wikidata/):
  raw_*.json              raw SPARQL result rows, one file per query (for provenance)
  palikas_wikidata.csv    one row per Wikidata item typed as a Nepal local level
  districts_wikidata.csv  districts with their province
  provinces_wikidata.csv  provinces

Nothing is cleaned or deduplicated here; items that look dissolved are only flagged.
Cleaning and matching happen on Day 2 (src/transform).

Run:  python -m src.ingest.wikidata
"""

from collections import defaultdict

import pandas as pd

from src.common import config as C
from src.common.http import PoliteSession
from src.common.io import write_json

ENTITY_PREFIX = "http://www.wikidata.org/entity/"

LABELS = """
  OPTIONAL { ?item rdfs:label ?labelEn FILTER(LANG(?labelEn) = "en") }
  OPTIONAL { ?item rdfs:label ?labelNe FILTER(LANG(?labelNe) = "ne") }
"""


def class_selector(classes: list[str]) -> str:
    values = " ".join(f"wd:{q}" for q in classes)
    return f"""
  VALUES ?cls {{ {values} }}
  ?item p:P31 ?st . ?st ps:P31 ?cls .
  OPTIONAL {{ ?st pq:P582 ?classEnd }}
"""


def item_selector(qids: list[str], cls_value: str) -> str:
    values = " ".join(f"wd:{q}" for q in qids)
    return f"""
  VALUES ?item {{ {values} }}
  BIND("{cls_value}" AS ?cls)
"""


def core_query(selector: str) -> str:
    return f"""
SELECT ?item ?cls ?classEnd ?labelEn ?labelNe ?enwiki ?osm ?dissolved ?nStatements ?nSitelinks ?isVdc WHERE {{
  {selector}
  {LABELS}
  OPTIONAL {{ ?a schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?enwiki }}
  OPTIONAL {{ ?item wdt:P402 ?osm }}
  OPTIONAL {{ ?item wdt:P576 ?dissolved }}
  OPTIONAL {{ ?item wikibase:statements ?nStatements }}
  OPTIONAL {{ ?item wikibase:sitelinks ?nSitelinks }}
  BIND(EXISTS {{ ?item p:P31/ps:P31 wd:{C.CLASS_VDC} }} AS ?isVdc)
}}"""


def parents_query(selector: str) -> str:
    return f"""
SELECT ?item ?parent ?parentCls ?parentLabel WHERE {{
  {selector}
  ?item wdt:P131 ?parent .
  ?parent wdt:P31 ?parentCls .
  FILTER(?parentCls IN (wd:{C.CLASS_DISTRICT}, wd:{C.CLASS_PROVINCE}))
  OPTIONAL {{ ?parent rdfs:label ?parentLabel FILTER(LANG(?parentLabel) = "en") }}
}}"""


def population_query(selector: str) -> str:
    return f"""
SELECT ?item ?pop ?popDate ?popRef WHERE {{
  {selector}
  ?item p:P1082 ?ps . ?ps ps:P1082 ?pop .
  OPTIONAL {{ ?ps pq:P585 ?popDate }}
  OPTIONAL {{ ?ps prov:wasDerivedFrom/pr:P854 ?popRef }}
}}"""


def admin_query(cls: str, parent_cls: str | None) -> str:
    parent = (
        f"OPTIONAL {{ ?item wdt:P131 ?parent . ?parent wdt:P31 wd:{parent_cls} }}"
        if parent_cls
        else ""
    )
    return f"""
SELECT ?item ?labelEn ?labelNe ?enwiki ?parent WHERE {{
  ?item wdt:P31 wd:{cls} .
  {LABELS}
  OPTIONAL {{ ?a schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?enwiki }}
  {parent}
}}"""


def flatten_bindings(result: dict) -> list[dict]:
    """Turn a SPARQL JSON result into plain dicts, stripping the entity URI prefix."""
    rows = []
    for binding in result["results"]["bindings"]:
        rows.append({k: v["value"].removeprefix(ENTITY_PREFIX) for k, v in binding.items()})
    return rows


def sparql(session: PoliteSession, query: str) -> list[dict]:
    resp = session.get(
        C.WIKIDATA_SPARQL,
        params={"query": query},
        headers={"Accept": "application/sparql-results+json"},
    )
    return flatten_bindings(resp.json())


def resolve_enwiki_titles(session: PoliteSession, titles: list[str]) -> dict[str, str]:
    """Map English Wikipedia titles to Wikidata QIDs (follows redirects)."""
    resp = session.get(
        C.WIKIPEDIA_API,
        params={
            "action": "query",
            "titles": "|".join(titles),
            "prop": "pageprops",
            "ppprop": "wikibase_item",
            "redirects": 1,
            "format": "json",
            "formatversion": 2,
        },
    )
    data = resp.json()["query"]
    # Map each requested title through normalisation and redirects to its final title.
    alias = {t: t for t in titles}
    for step in ("normalized", "redirects"):
        for m in data.get(step, []):
            for k, v in alias.items():
                if v == m["from"]:
                    alias[k] = m["to"]
    qid_by_final = {
        p["title"]: p.get("pageprops", {}).get("wikibase_item") for p in data["pages"]
    }
    return {t: qid_by_final.get(alias[t]) for t in titles}


def _join(values) -> str:
    return "|".join(sorted({v for v in values if v}))


def build_palika_table(core: list[dict], parents: list[dict], pops: list[dict]) -> pd.DataFrame:
    """One row per item. Multi-valued fields are '|'-joined; nothing is dropped."""
    items: dict[str, dict] = {}
    for r in core:
        row = items.setdefault(
            r["item"],
            {
                "qid": r["item"],
                "types": set(),
                "class_end": set(),
                "current_types": set(),
                "label_en": r.get("labelEn"),
                "label_ne": r.get("labelNe"),
                "enwiki_title": r.get("enwiki"),
                "osm_relation": set(),
                "dissolved": r.get("dissolved"),
                "n_statements": int(r["nStatements"]) if r.get("nStatements") else None,
                "n_sitelinks": int(r["nSitelinks"]) if r.get("nSitelinks") else None,
                # also typed as a pre-2017 village development committee (VDC)
                "is_vdc": r.get("isVdc") == "true",
            },
        )
        row["types"].add(C.PALIKA_CLASSES.get(r["cls"], r["cls"]))
        if r.get("classEnd"):
            row["class_end"].add(r["classEnd"])
        else:
            row["current_types"].add(C.PALIKA_CLASSES.get(r["cls"], r["cls"]))
        if r.get("osm"):
            row["osm_relation"].add(r["osm"])

    districts, provinces = defaultdict(set), defaultdict(set)
    for r in parents:
        target = districts if r["parentCls"] == C.CLASS_DISTRICT else provinces
        target[r["item"]].add((r["parent"], r.get("parentLabel", "")))

    pop_by_item = defaultdict(list)
    for r in pops:
        pop_by_item[r["item"]].append(r)

    out = []
    for qid, row in items.items():
        p = sorted(pop_by_item.get(qid, []), key=lambda x: x.get("popDate", ""), reverse=True)
        latest = p[0] if p else {}
        out.append(
            {
                **{k: v for k, v in row.items() if not isinstance(v, set)},
                "types": _join(row["types"]),
                "class_end": _join(row["class_end"]),
                "current_types": _join(row["current_types"]),
                "osm_relation": _join(row["osm_relation"]),
                "district_qids": _join(q for q, _ in districts[qid]),
                "district_labels": _join(lbl for _, lbl in districts[qid]),
                "province_qids": _join(q for q, _ in provinces[qid]),
                "province_labels": _join(lbl for _, lbl in provinces[qid]),
                "population_latest": latest.get("pop"),
                "population_date": (latest.get("popDate") or "")[:10] or None,
                "population_ref": latest.get("popRef"),
                "n_population_values": len({x["pop"] for x in p}),
                # Dissolved = a dissolution date, or every palika class has ended. An item that
                # ended an old class but holds a current one (Anbu Khaireni) is current.
                "looks_dissolved": bool(row["dissolved"] or not row["current_types"]),
            }
        )
    return pd.DataFrame(out).sort_values(["types", "label_en"], na_position="last")


def build_admin_table(rows: list[dict]) -> pd.DataFrame:
    items: dict[str, dict] = {}
    for r in rows:
        row = items.setdefault(
            r["item"],
            {
                "qid": r["item"],
                "label_en": r.get("labelEn"),
                "label_ne": r.get("labelNe"),
                "enwiki_title": r.get("enwiki"),
                "parents": set(),
            },
        )
        if r.get("parent"):
            row["parents"].add(r["parent"])
    return pd.DataFrame(
        [{**r, "parent_qids": _join(r.pop("parents"))} for r in items.values()]
    ).sort_values("label_en", na_position="last")


def main() -> None:
    session = PoliteSession(min_interval=1.5)
    out = C.RAW_WIKIDATA

    print("Resolving the 6 metropolitan cities from Wikipedia titles ...")
    metro = resolve_enwiki_titles(session, C.METROPOLITAN_ENWIKI_TITLES)
    missing = [t for t, q in metro.items() if not q]
    if missing:
        print(f"  WARNING: no QID for {missing}")
    metro_qids = [q for q in metro.values() if q]
    write_json(out / "metropolitan_seed.json", metro)

    selectors = {
        "classes": class_selector(list(C.PALIKA_CLASSES)),
        "metro": item_selector(metro_qids, "metropolitan_city"),
    }
    core, parents, pops = [], [], []
    for name, sel in selectors.items():
        for kind, builder, sink in (
            ("core", core_query, core),
            ("parents", parents_query, parents),
            ("population", population_query, pops),
        ):
            print(f"Querying {kind} ({name}) ...")
            rows = sparql(session, builder(sel))
            write_json(out / f"raw_{kind}_{name}.json", rows)
            sink.extend(rows)

    palikas = build_palika_table(core, parents, pops)
    palikas.to_csv(out / "palikas_wikidata.csv", index=False, encoding="utf-8")

    print("Querying districts and provinces ...")
    districts = sparql(session, admin_query(C.CLASS_DISTRICT, C.CLASS_PROVINCE))
    provinces = sparql(session, admin_query(C.CLASS_PROVINCE, None))
    write_json(out / "raw_districts.json", districts)
    write_json(out / "raw_provinces.json", provinces)
    build_admin_table(districts).to_csv(out / "districts_wikidata.csv", index=False, encoding="utf-8")
    build_admin_table(provinces).to_csv(out / "provinces_wikidata.csv", index=False, encoding="utf-8")

    current = palikas[~palikas["looks_dissolved"]]
    print("\nWikidata summary")
    print(f"  items typed as a local level: {len(palikas)} (not dissolved: {len(current)})")
    print(current["types"].value_counts().to_string())
    print(f"  with English Wikipedia page: {current['enwiki_title'].notna().sum()}")
    print(f"  with district link:          {(current['district_qids'] != '').sum()}")
    print(f"  with population value:       {current['population_latest'].notna().sum()}")
    print(f"  with OSM relation ID:        {(current['osm_relation'] != '').sum()}")
    print(f"  districts: {len(set(r['item'] for r in districts))} (expected {C.EXPECTED['districts']})")
    print(f"  provinces: {len(set(r['item'] for r in provinces))} (expected {C.EXPECTED['provinces']})")


if __name__ == "__main__":
    main()
