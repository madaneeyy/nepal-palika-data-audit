"""Day 1 - write a coverage summary of the three raw sources to data/raw/DAY1_SUMMARY.md.

Run:  python -m src.ingest.summary
"""

from datetime import date

import pandas as pd

from src.common import config as C
from src.common.io import read_jsonl


def coverage_rows(wd: pd.DataFrame, osm: pd.DataFrame, wp: pd.DataFrame) -> list[tuple]:
    current = wd[~wd["looks_dissolved"]]
    local = osm[osm["admin_level"] == C.OSM_LEVELS["local_level"]]
    text = wp["wikitext"].fillna("")
    return [
        ("Wikidata", "items typed as a local level (not dissolved)", len(current), C.EXPECTED["local_levels"]),
        ("Wikidata", "... with English Wikipedia link", int(current["enwiki_title"].notna().sum()), None),
        ("Wikidata", "... with a district link", int((current["district_qids"].fillna("") != "").sum()), None),
        ("Wikidata", "... with a population value", int(current["population_latest"].notna().sum()), None),
        ("Wikidata", "... with an OSM relation ID", int((current["osm_relation"].fillna("") != "").sum()), None),
        ("OSM", "provinces (level 4)", int((osm["admin_level"] == C.OSM_LEVELS["province"]).sum()), C.EXPECTED["provinces"]),
        ("OSM", "districts (level 6)", int((osm["admin_level"] == C.OSM_LEVELS["district"]).sum()), C.EXPECTED["districts"]),
        ("OSM", "local levels (level 7)", len(local), C.EXPECTED["local_levels"]),
        ("OSM", "... with a wikidata tag", int(local["wikidata"].notna().sum()), None),
        ("OSM", "... with a name:en tag", int(local["name_en"].notna().sum()), None),
        ("OSM", "wards (level 9)", int((osm["admin_level"] == C.OSM_LEVELS["ward"]).sum()), C.EXPECTED["wards"]),
        ("Wikipedia", "articles downloaded", len(wp), None),
        ("Wikipedia", "... with an infobox", int(text.str.contains(r"\{\{\s*Infobox", case=False).sum()), None),
        ("Wikipedia", "... with infobox population_total", int(text.str.contains(r"population_total\s*=\s*\d", case=False).sum()), None),
    ]


def render(rows: list[tuple], wd: pd.DataFrame) -> str:
    lines = [
        f"# Day 1 data summary ({date.today().isoformat()})",
        "",
        "| Source | Measure | Count | Expected |",
        "|---|---|---:|---:|",
    ]
    lines += [f"| {s} | {m} | {n} | {'' if e is None else e} |" for s, m, n, e in rows]
    current = wd[~wd["looks_dissolved"]]
    lines += [
        "",
        "## Wikidata local-level types (not dissolved)",
        "",
        "| Type | Count | Expected |",
        "|---|---:|---:|",
    ]
    for t, n in current["types"].value_counts().items():
        lines.append(f"| {t} | {n} | {C.EXPECTED.get(t, '')} |")
    lines += [
        "",
        "## Issues for Day 2",
        "",
        f"- Wikidata has {len(current)} current local-level items for {C.EXPECTED['local_levels']} real ones: "
        "find duplicates and pre-2017 entities (items without an English Wikipedia link are the first suspects).",
        "- Items with more than one type, and items with no district link, need checking.",
        "- OSM has fewer local levels and wards than expected: list which ones are missing.",
        "- Few OSM boundaries carry a wikidata tag, so OSM ↔ Wikidata matching must use names "
        "(name:en / name, plus district containment) for most local levels.",
        "- Wikipedia infobox populations far exceed Wikidata's: parse `population_total` and "
        "`population_as_of`, and keep only 2021 census values as gold answers.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    wd = pd.read_csv(
        C.RAW_WIKIDATA / "palikas_wikidata.csv",
        encoding="utf-8",
        dtype={"osm_relation": str, "district_qids": str, "province_qids": str},
    )
    osm = pd.read_csv(C.RAW_OSM / "osm_units.csv", encoding="utf-8", dtype={"admin_level": str})
    wp = pd.DataFrame(read_jsonl(C.RAW_WIKIPEDIA / "pages.jsonl"))
    md = render(coverage_rows(wd, osm, wp), wd)
    path = C.RAW / "DAY1_SUMMARY.md"
    path.write_text(md, encoding="utf-8")
    print(md)
    print(f"Written to {path}")


if __name__ == "__main__":
    main()
