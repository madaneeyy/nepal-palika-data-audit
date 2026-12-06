"""Day 2 - normalise the Wikidata palika table: canonical district/province and type signals.

Output: data/interim/wikidata_palikas.csv (one row per Wikidata item, nothing dropped)

Run:  python -m src.transform.parse_wikidata
"""

import pandas as pd

from src.common import config as C
from src.transform.districts import DistrictResolver
from src.transform.text import name_key, type_from_nepali


def main() -> None:
    wd = pd.read_csv(C.RAW_WIKIDATA / "palikas_wikidata.csv", encoding="utf-8", dtype=str)
    res = DistrictResolver.load()

    rows = []
    for _, r in wd.iterrows():
        links = [q for q in str(r.get("district_qids") or "").split("|") if q and q != "nan"]
        # Map links to duplicate district items (e.g. "Parasi District") onto the canonical one.
        resolved = {q: res.resolve(q)[0] for q in links}
        canonical = sorted({c for c in resolved.values() if res.is_canonical(c)})
        district = canonical[0] if len(canonical) == 1 else None
        rows.append(
            {
                "qid": r["qid"],
                "label_en": r["label_en"],
                "label_ne": r["label_ne"],
                "name_key": name_key(r["label_en"]),
                "enwiki_title": r["enwiki_title"],
                "types": r["types"],
                "current_types": r["current_types"],
                "type_from_ne": type_from_nepali(r["label_ne"]),
                "district_links": len(links),
                "noncanonical_district_links": "|".join(q for q in links if not res.is_canonical(q)),
                "district_qid": district,
                "district_name": res.name_of.get(district),
                "province_qid": res.province_of.get(district),
                "province_name": res.province_name_of.get(district),
                "province_link_qids": r.get("province_qids"),
                "population": r["population_latest"],
                "population_date": r["population_date"],
                "osm_relation_link": r["osm_relation"],
                "n_statements": r["n_statements"],
                "n_sitelinks": r["n_sitelinks"],
                "looks_dissolved": r["looks_dissolved"] == "True",
                "is_vdc": r.get("is_vdc") == "True",
            }
        )
    out = pd.DataFrame(rows)
    out.to_csv(C.INTERIM / "wikidata_palikas.csv", index=False, encoding="utf-8")

    cur = out[~out["looks_dissolved"]]
    print("Wikidata parse summary (not dissolved)")
    print(f"  items: {len(cur)}")
    print(f"  with exactly one canonical district: {cur['district_qid'].notna().sum()}")
    print(f"  with no district link: {(cur['district_links'] == 0).sum()}")
    print(f"  linked to a non-canonical district (e.g. old Rukum): {(cur['noncanonical_district_links'] != '').sum()}")
    print(f"  with more than one district link: {(cur['district_links'] > 1).sum()}")


if __name__ == "__main__":
    main()
