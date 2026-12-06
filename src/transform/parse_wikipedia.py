"""Day 2 - parse the downloaded Wikipedia articles into a tidy table.

Output: data/interim/wikipedia_palikas.csv (one row per article)

Run:  python -m src.transform.parse_wikipedia
"""

import pandas as pd

from src.common import config as C
from src.common.io import read_jsonl
from src.transform.districts import DistrictResolver
from src.transform.text import name_key, type_from_nepali
from src.transform.wikitext import parse_article


def main() -> None:
    pages = read_jsonl(C.RAW_WIKIPEDIA / "pages.jsonl")
    res = DistrictResolver.load()

    rows = []
    for p in pages:
        requested = p.get("requested_title") or p["title"]
        redirected = requested != p["title"]
        # A sitelink that redirects to a district article (Kanchanrup -> Saptari District) says
        # nothing about the palika: keep the row for the finding, drop the parsed content.
        not_palika = redirected and p["title"].endswith(" District")
        a = parse_article(None if not_palika else p.get("wikitext"))
        qid, how = res.resolve(a["district_link"])
        if qid is None and a["district_text"]:
            qid, how = res.resolve(a["district_text"])
        canonical = res.is_canonical(qid)
        rows.append(
            {
                "qid": p.get("qid"),
                "title": p["title"],
                "requested_title": requested,
                "redirected": redirected,
                "redirect_to_non_palika": not_palika,
                "name_key": name_key(p["title"]),
                "article_length": p.get("length"),
                "last_edit": p.get("last_edit"),
                **a,
                "type_from_ne": type_from_nepali(a["native_name"]),
                "district_qid": qid if canonical else None,
                "district_noncanonical_qid": qid if qid and not canonical else None,
                "district_resolved_by": how,
                "district_name": res.name_of.get(qid) if canonical else None,
                "province_qid": res.province_of.get(qid) if canonical else None,
                "province_name": res.province_name_of.get(qid) if canonical else None,
            }
        )
    out = pd.DataFrame(rows)
    out.to_csv(C.INTERIM / "wikipedia_palikas.csv", index=False, encoding="utf-8")

    print("Wikipedia parse summary")
    print(f"  articles: {len(out)}  (with infobox: {int(out['has_infobox'].sum())})")
    print(f"  district found: {out['district_link'].notna().sum()} "
          f"(infobox {int((out['district_from'] == 'infobox').sum())}, lead {int((out['district_from'] == 'lead').sum())})")
    print(f"  ... resolved to a canonical district: {out['district_qid'].notna().sum()}")
    print("  ... resolution:", out["district_resolved_by"].value_counts().to_dict())
    print(f"  wards: {out['wards'].notna().sum()} (infobox {int((out['wards_from'] == 'infobox').sum())}, "
          f"text {int((out['wards_from'] == 'text').sum())})")
    print(f"  population: {out['population'].notna().sum()}; by year:",
          out["population_year"].value_counts().head(6).to_dict())
    print("  type:", out["type"].value_counts(dropna=False).to_dict())
    unresolved = out[out["district_link"].notna() & out["district_qid"].isna()]
    if len(unresolved):
        print("  unresolved district examples:",
              unresolved["district_link"].value_counts().head(8).to_dict())


if __name__ == "__main__":
    main()
