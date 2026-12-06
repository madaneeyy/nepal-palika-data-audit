"""Day 2 - turn raw OSM boundaries into tidy tables, using geometry as the independent signal.

For every local-level boundary (admin_level 7):
  - district and province = the polygons that contain its representative point
  - ward count            = distinct ward numbers of the palika's wards (name prefix + spatial join)
  - type                  = from the Nepali name suffix (गाउँपालिका, नगरपालिका, ...)
  - area_km2              = computed in UTM 45N

Outputs (data/interim/):
  districts_reference.csv  the 77 districts (Wikidata QID from the OSM tag) with their province
  osm_palikas.csv          one row per local-level boundary

Run:  python -m src.transform.parse_osm
"""

import re

import geopandas as gpd
import pandas as pd
from shapely.geometry import shape

from src.common import config as C
from src.common.io import read_json
from src.transform.text import name_key, type_from_english, type_from_nepali

UTM_NEPAL = "EPSG:32645"


def load_level(level: str) -> gpd.GeoDataFrame:
    fc = read_json(C.RAW_OSM / f"level{level}.geojson")
    rows = []
    for f in fc["features"]:
        tags = f["properties"].get("tags", {})
        rows.append(
            {
                "osm_relation": str(f["properties"]["id"]),
                "name": tags.get("name"),
                "name_en": tags.get("name:en"),
                "name_ne": tags.get("name:ne"),
                "wikidata": tags.get("wikidata"),
                "geometry": f["geometry"],
            }
        )
    df = pd.DataFrame(rows)
    df["geometry"] = [shape(g) for g in df["geometry"]]
    return gpd.GeoDataFrame(df, geometry="geometry", crs="EPSG:4326")


def contain(points: gpd.GeoDataFrame, polygons: gpd.GeoDataFrame, prefix: str) -> pd.DataFrame:
    """For each point, the polygon containing it (columns renamed with prefix)."""
    poly = polygons[["osm_relation", "name_en", "wikidata", "geometry"]].rename(
        columns={"osm_relation": f"{prefix}_osm", "name_en": f"{prefix}_name", "wikidata": f"{prefix}_qid"}
    )
    joined = gpd.sjoin(points, poly, how="left", predicate="within")
    # A point on a shared border can fall in two polygons; keep the first and count it.
    n = joined.groupby(level=0).size().rename(f"{prefix}_matches")
    joined = joined[~joined.index.duplicated(keep="first")]
    return joined.drop(columns=["index_right"]).join(n)


def ward_name_parts(name: str | None, ward_tag: str | None) -> tuple[str, int | None]:
    """'Rainadevi Chhahara-08' -> ('rainadebichahara', 8). The ward tag wins for the number.
    isdecimal() accepts Devanagari digits (int() reads them) but not superscripts like '¹'."""
    name = name or ""
    prefix = re.sub(r"[-\s]*(?:ward\s*(?:no\.?)?\s*)?\d+\s*$", "", name, flags=re.I)
    num = ward_tag if ward_tag and ward_tag.isdecimal() else (re.findall(r"[0-9]+", name) or [None])[-1]
    return name_key(prefix), int(num) if num else None


def ward_counts(palikas: gpd.GeoDataFrame, district_of: pd.Series) -> pd.DataFrame:
    """Wards per palika. A ward's bbox centre can fall in a neighbouring palika, so counting
    centres alone is off by one at borders. Instead: find each palika's ward-name prefix from
    the wards whose centre lies inside it, then count distinct ward numbers with that prefix
    anywhere in the same district. Falls back to the spatial count when the prefix is unclear."""
    raw = read_json(C.RAW_OSM / "raw_level9_wards.json")
    rows = []
    for e in raw["elements"]:
        if e.get("type") != "relation" or "center" not in e:
            continue
        tags = e.get("tags", {})
        prefix, num = ward_name_parts(tags.get("name"), tags.get("ward"))
        rows.append({"ward_osm": str(e["id"]), "prefix": prefix, "num": num,
                     "lon": e["center"]["lon"], "lat": e["center"]["lat"]})
    wards = gpd.GeoDataFrame(rows, geometry=gpd.points_from_xy([r["lon"] for r in rows], [r["lat"] for r in rows]),
                             crs="EPSG:4326")
    joined = gpd.sjoin(wards, palikas[["osm_relation", "geometry"]], how="inner", predicate="within")
    joined["district"] = joined["osm_relation"].map(district_of)
    spatial = joined.groupby("osm_relation").size()

    dominant = joined[joined["prefix"] != ""].groupby("osm_relation")["prefix"].agg(lambda s: s.mode().iloc[0])
    # Only trust a prefix shared by at least half of the wards inside the palika.
    share = joined.groupby("osm_relation").apply(
        lambda g: (g["prefix"] == dominant.get(g.name)).mean(), include_groups=False)
    dominant = dominant[share.reindex(dominant.index) >= 0.5]
    # A prefix shared by two palikas of one district can't be attributed by name.
    shared = dominant.groupby([dominant.map(district_of), dominant]).transform("size") > 1
    out = pd.DataFrame({"ward_count_spatial": spatial})
    by_name, ward_max = {}, {}
    for rel, prefix in dominant[~shared].items():
        w = joined[(joined["prefix"] == prefix) & (joined["district"] == district_of.get(rel))]
        nums = set(w["num"].dropna().astype(int))
        by_name[rel], ward_max[rel] = len(nums), max(nums, default=None)
    out["ward_count"] = pd.Series(by_name)
    out["ward_count"] = out["ward_count"].fillna(out["ward_count_spatial"])
    out["ward_count_method"] = ["name" if r in by_name else "spatial" for r in out.index]
    out["ward_max"] = pd.Series(ward_max)
    return out


def main() -> None:
    provinces, districts, palikas = load_level("4"), load_level("6"), load_level("7")
    districts["osm_wikidata_tag"] = districts["wikidata"]
    districts["wikidata"] = districts["wikidata"].replace(C.OSM_DISTRICT_QID_FIXES)

    # Districts -> province (reference table keyed by the district's Wikidata QID).
    d_pts = districts.copy()
    d_pts["geometry"] = districts.representative_point()
    ref = contain(d_pts, provinces, "province")
    ref = ref.rename(columns={"wikidata": "district_qid", "name_en": "district_name",
                              "osm_relation": "district_osm"})
    ref = ref[["district_qid", "district_name", "name", "district_osm", "osm_wikidata_tag",
               "province_qid", "province_name", "province_osm"]]
    C.INTERIM.mkdir(parents=True, exist_ok=True)
    ref.to_csv(C.INTERIM / "districts_reference.csv", index=False, encoding="utf-8")

    # Local levels -> district, province, wards, type, area.
    pts = palikas.copy()
    pts["geometry"] = palikas.representative_point()
    out = contain(pts, districts, "district")
    out = contain(out, provinces, "province")
    out["lat"], out["lon"] = pts.geometry.y, pts.geometry.x
    out["area_km2"] = palikas.to_crs(UTM_NEPAL).area.div(1e6).round(2)
    wc = ward_counts(palikas, out.set_index("osm_relation")["district_qid"])
    out = out.join(wc, on="osm_relation")
    for col in ("ward_count", "ward_count_spatial"):
        out[col] = out[col].fillna(0).astype(int)
    out["ward_count_method"] = out["ward_count_method"].fillna("none")
    out["type_from_ne"] = [type_from_nepali(n) or type_from_nepali(ne)
                           for n, ne in zip(out["name"], out["name_ne"], strict=True)]
    out["type_from_en"] = [type_from_english(n) for n in out["name_en"]]
    out = pd.DataFrame(out.drop(columns="geometry"))
    out.to_csv(C.INTERIM / "osm_palikas.csv", index=False, encoding="utf-8")

    print("OSM parse summary")
    print(f"  districts reference: {len(ref)} (with province: {ref['province_qid'].notna().sum()})")
    print(f"  local levels: {len(out)}")
    print(f"  ... located in a district: {out['district_qid'].notna().sum()}")
    print(f"  ... with wards counted: {(out['ward_count'] > 0).sum()} (total wards {out['ward_count'].sum()})")
    print(f"  ... type from Nepali name: {out['type_from_ne'].notna().sum()}")
    print(out["type_from_ne"].value_counts(dropna=False).to_string())


if __name__ == "__main__":
    main()
