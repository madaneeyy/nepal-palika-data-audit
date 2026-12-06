"""Day 5 - parse the official register (HDX COD-AB level 3) and link it to the OSM boundaries.

Each official unit is linked to the OSM local-level boundary it overlaps most, by area, in UTM
45N. A link needs mutual best overlap and intersection-over-union >= MIN_IOU, so a name is
never needed to link (names are then compared as a check).

Outputs (data/interim/):
  hdx_units.csv    one row per official unit (775): pcode, official name, type, canonical
                   district, province, and the linked OSM boundary with its IoU
Run:  python -m src.transform.parse_hdx
"""

import geopandas as gpd
import pandas as pd

from src.common import config as C
from src.transform.districts import DistrictResolver
from src.transform.parse_osm import UTM_NEPAL, load_level
from src.transform.text import name_key

TYPE_CODES = {"1": "metropolitan_city", "2": "sub_metropolitan_city", "3": "municipality",
              "4": "rural_municipality", "5": "protected_area"}
MIN_IOU = 0.5


def unit_type(pcode: str) -> str | None:
    """'NP0101301' -> 'municipality' (7th character)."""
    return TYPE_CODES.get(pcode[6]) if isinstance(pcode, str) and len(pcode) >= 9 else None


def load_hdx() -> gpd.GeoDataFrame:
    g = gpd.read_file(C.RAW_HDX / "npl_admin3.geojson")
    g = g[["adm3_name", "adm3_pcode", "adm2_name", "adm2_pcode", "adm1_name", "valid_on", "version", "geometry"]]
    g = g.rename(columns={"adm3_name": "official_name", "adm3_pcode": "pcode", "adm2_name": "official_district",
                          "adm1_name": "official_province"})
    g["official_type"] = g["pcode"].map(unit_type)
    return g


def overlap_links(hdx: gpd.GeoDataFrame, osm: gpd.GeoDataFrame) -> pd.DataFrame:
    """Mutual-best area overlap between official units and OSM boundaries."""
    a = hdx[["pcode", "geometry"]].to_crs(UTM_NEPAL)
    b = osm[["osm_relation", "geometry"]].to_crs(UTM_NEPAL)
    a["geometry"], b["geometry"] = a.make_valid(), b.make_valid()
    a["area_a"], b["area_b"] = a.area, b.area
    inter = gpd.overlay(a, b, how="intersection", keep_geom_type=True)
    inter["inter"] = inter.area
    inter["iou"] = inter["inter"] / (inter["area_a"] + inter["area_b"] - inter["inter"])
    best_a = inter.loc[inter.groupby("pcode")["iou"].idxmax(), ["pcode", "osm_relation", "iou"]]
    best_b = inter.loc[inter.groupby("osm_relation")["iou"].idxmax(), ["osm_relation", "pcode"]]
    mutual = best_a.merge(best_b, on=["pcode", "osm_relation"])
    return mutual[mutual["iou"] >= MIN_IOU].assign(iou=lambda d: d["iou"].round(3))


def main() -> None:
    hdx = load_hdx()
    osm = load_level("7")
    res = DistrictResolver.load()
    links = overlap_links(hdx, osm)

    out = pd.DataFrame(hdx.drop(columns="geometry"))
    resolved = out["official_district"].map(lambda n: res.resolve(n)[0])
    out["district_qid"] = resolved.where(resolved.map(res.is_canonical))
    out["district_name"] = out["district_qid"].map(res.name_of)
    out["province_qid"] = out["district_qid"].map(res.province_of)
    out["name_key"] = out["official_name"].map(name_key)
    out = out.merge(links, on="pcode", how="left")
    osm_names = osm.set_index("osm_relation")
    out["osm_name"] = out["osm_relation"].map(lambda r: (osm_names.at[r, "name_en"] or osm_names.at[r, "name"])
                                              if isinstance(r, str) else None)
    out.to_csv(C.INTERIM / "hdx_units.csv", index=False, encoding="utf-8")

    local = out[out["official_type"] != "protected_area"]
    print("HDX official register (COD-AB level 3)")
    print(f"  units: {len(out)}; by type: {out['official_type'].value_counts().to_dict()}")
    print(f"  districts resolved to canonical: {out['district_qid'].notna().sum()}/{len(out)}")
    print(f"  local levels linked to an OSM boundary (IoU >= {MIN_IOU}): {local['osm_relation'].notna().sum()}/{len(local)}")
    print(f"  IoU of links: median {local['iou'].median():.3f}, below 0.8: {(local['iou'] < 0.8).sum()}")
    print("  local levels with no OSM boundary:",
          local.loc[local["osm_relation"].isna(), ["official_name", "official_district", "official_type"]]
          .values.tolist())
    linked = set(out["osm_relation"].dropna())
    print("  OSM boundaries with no official unit:",
          osm.loc[~osm["osm_relation"].isin(linked), ["osm_relation", "name"]].values.tolist())


if __name__ == "__main__":
    main()
