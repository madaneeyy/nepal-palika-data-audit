"""Day 1 - download Nepal's administrative boundaries from OpenStreetMap (Overpass API).

Uses Overpass instead of the 396 MB Geofabrik extract: we only need admin boundaries.

Outputs (data/raw/osm/):
  raw_level{4,6,7}.json        raw Overpass responses with geometry (provinces, districts, local levels)
  level{4,6,7}.geojson         polygons built from the raw responses
  raw_level9_wards.json        wards as centre points + tags (used for ward counts)
  osm_units.csv                one row per boundary (all levels) with name / wikidata tags

Data (c) OpenStreetMap contributors, ODbL 1.0.

Run:  python -m src.ingest.osm
"""

import osm2geojson
import pandas as pd

from src.common import config as C
from src.common.http import PoliteSession
from src.common.io import read_json, write_json

AREA = 'area["ISO3166-1"="NP"][admin_level=2]->.np;'
TAG_KEYS = ["name", "name:en", "name:ne", "wikidata", "wikipedia", "ref", "designation"]


def overpass(session: PoliteSession, body: str, timeout: int = 600) -> dict:
    query = f"[out:json][timeout:{timeout}];{AREA}{body}"
    return session.post(C.OVERPASS_API, data={"data": query}).json()


def units_table(elements: list[dict], level: str) -> pd.DataFrame:
    rows = []
    for e in elements:
        if e.get("type") != "relation":
            continue
        tags = e.get("tags", {})
        if tags.get("admin_level") != level:
            continue
        row = {"osm_relation": str(e["id"]), "admin_level": level}
        row.update({k.replace(":", "_"): tags.get(k) for k in TAG_KEYS})
        if "center" in e:
            row["lat"], row["lon"] = e["center"]["lat"], e["center"]["lon"]
        rows.append(row)
    return pd.DataFrame(rows)


def to_geojson(raw: dict) -> dict:
    """Assemble relation polygons; keeps only (Multi)Polygon features."""
    fc = osm2geojson.json2geojson(raw)
    fc["features"] = [
        f for f in fc["features"] if f["geometry"]["type"] in ("Polygon", "MultiPolygon")
    ]
    return fc


def main(refresh: bool = False) -> None:
    session = PoliteSession(min_interval=5.0, timeout=900)
    out = C.RAW_OSM
    tables = []

    for name in ("province", "district", "local_level"):
        level = C.OSM_LEVELS[name]
        raw_path = out / f"raw_level{level}.json"
        if raw_path.exists() and not refresh:
            print(f"Using cached {raw_path.name}")
            raw = read_json(raw_path)
        else:
            print(f"Downloading admin_level={level} ({name}) with geometry ...")
            raw = overpass(session, f"rel(area.np)[boundary=administrative][admin_level={level}];out geom;")
            write_json(raw_path, raw)
        fc = to_geojson(raw)
        write_json(out / f"level{level}.geojson", fc)
        t = units_table(raw["elements"], level)
        t["has_polygon"] = t["osm_relation"].isin(
            {str(f["properties"].get("id")) for f in fc["features"]}
        )
        tables.append(t)
        print(f"  {len(t)} relations, {int(t['has_polygon'].sum())} with a valid polygon")

    print("Downloading admin_level=9 (wards) as centre points ...")
    level = C.OSM_LEVELS["ward"]
    wards = overpass(session, f"rel(area.np)[boundary=administrative][admin_level={level}];out center tags;")
    write_json(out / "raw_level9_wards.json", wards)
    tables.append(units_table(wards["elements"], level))

    units = pd.concat(tables, ignore_index=True)
    units.to_csv(out / "osm_units.csv", index=False, encoding="utf-8")

    counts = units["admin_level"].value_counts()
    print("\nOSM summary")
    for name, lvl in C.OSM_LEVELS.items():
        exp = C.EXPECTED.get({"province": "provinces", "district": "districts",
                              "local_level": "local_levels", "ward": "wards"}[name])
        print(f"  {name:12s} level {lvl}: {counts.get(lvl, 0):5d} (expected {exp})")
    local = units[units["admin_level"] == C.OSM_LEVELS["local_level"]]
    print(f"  local levels with wikidata tag: {local['wikidata'].notna().sum()}")
    print(f"  local levels with name:en tag:  {local['name_en'].notna().sum()}")


if __name__ == "__main__":
    main()
