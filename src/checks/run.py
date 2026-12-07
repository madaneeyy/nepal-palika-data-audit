"""Day 4 - run all data-quality rules and write the findings and the clean palika table.

Inputs: data/interim/ (Days 2-3) and data/raw/wikidata/statement_references.csv
        (python -m src.ingest.wikidata_refs)
Outputs (data/clean/):
  findings.csv          one row per finding (see src/checks/rules.py for the fields)
  palikas.csv           one row per OSM boundary: reference values + IDs in every source
  FINDINGS_SUMMARY.md

Run:  python -m src.checks.run
"""

import pandas as pd

from src.checks.rules import CURRENT_CENSUS, Context, run_rules
from src.common import config as C


def read(path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8", dtype=str)


def build_base() -> pd.DataFrame:
    links = read(C.INTERIM / "palika_links.csv")
    osm = read(C.INTERIM / "osm_palikas.csv")[
        ["osm_relation", "ward_count", "ward_count_method", "ward_max", "type_from_ne", "type_from_en",
         "area_km2", "lat", "lon", "name"]]
    osm = osm.rename(columns={c: f"osm_{c}" for c in osm.columns if c != "osm_relation"})
    osm = osm.rename(columns={"osm_name": "osm_name_tag"})  # raw name=; links' osm_name is the Latin name
    wd = read(C.INTERIM / "wikidata_palikas.csv")[
        ["qid", "current_types", "type_from_ne", "district_links", "noncanonical_district_links",
         "population", "population_date", "n_sitelinks"]]
    wd = wd.rename(columns={c: f"wd_{c}" for c in wd.columns if c != "qid"})
    wp = read(C.INTERIM / "wikipedia_palikas.csv")
    wp = wp.rename(columns={c: f"wp_{c}" for c in wp.columns if c != "qid"})
    nso = read(C.INTERIM / "nso_palikas.csv")[["pcode", "population", "households", "wards", "nso_name"]]
    nso = nso.rename(columns={"population": "nso_population", "households": "nso_households", "wards": "nso_wards"})
    base = links.merge(osm, on="osm_relation", how="left").merge(wd, on="qid", how="left")
    return base.merge(wp, on="qid", how="left").merge(nso, on="pcode", how="left")


def build_context() -> Context:
    ref = read(C.INTERIM / "districts_reference.csv")
    review = read(C.INTERIM / "match_review.csv")
    district_items = set(read(C.RAW_WIKIDATA / "districts_wikidata.csv")["qid"]) | set(ref["district_qid"])
    return Context(
        base=build_base(),
        status=read(C.INTERIM / "wikidata_status.csv"),
        wikidata=read(C.INTERIM / "wikidata_palikas.csv"),
        references=read(C.RAW_WIKIDATA / "statement_references.csv"),
        district_items=district_items,
        provinces=ref[["province_qid", "province_name"]].drop_duplicates(),
        review_districts=set(review.loc[review["wikidata_items"].notna(), "district_qid"]),
        # only overrides whose wrong tag is still on an OSM district boundary (fixed ones drop out)
        district_tag_fixes={w: r for w, r in C.OSM_DISTRICT_QID_FIXES.items()
                            if w in set(ref["osm_wikidata_tag"].dropna())},
        district_names=dict(zip(ref["district_qid"], ref["district_name"], strict=True)),
    )


def best_population(r: pd.Series) -> tuple:
    """Prefer a 2021-census value; otherwise the most recent one. Returns (value, year, source)."""
    cands = []
    for src, pop, year in (("wikidata", r.get("wd_population"), str(r.get("wd_population_date"))[:4]),
                           ("wikipedia", r.get("wp_population"), r.get("wp_population_year"))):
        try:
            cands.append((int(float(year)), int(float(pop)), src))
        except (TypeError, ValueError):
            continue
    if not cands:
        return None, None, None
    year, pop, src = max(cands, key=lambda c: (c[0] == CURRENT_CENSUS, c[0], c[2] == "wikidata"))
    return pop, year, src


def palika_table(base: pd.DataFrame, findings: pd.DataFrame) -> pd.DataFrame:
    per = findings[findings["pcode"].notna()]
    counted = per[per["severity"].isin(["error", "stale"]) & (per["confidence"] == "high")]
    n_err = counted[counted["severity"] == "error"].groupby("pcode").size()
    n_stale = counted[counted["severity"] == "stale"].groupby("pcode").size()
    n_gap = per[(per["severity"] == "gap") & (per["confidence"] == "high")].groupby("pcode").size()
    # Official census population where available; otherwise the best value from the open sources.
    pops = base.apply(best_population, axis=1, result_type="expand")
    pops.columns = ["population", "population_year", "population_source"]
    has_nso = base["nso_population"].notna()
    pops.loc[has_nso, "population"] = pd.to_numeric(base.loc[has_nso, "nso_population"])
    pops.loc[has_nso, "population_year"] = CURRENT_CENSUS
    pops.loc[has_nso, "population_source"] = "NSO census 2021"
    real_article = base["wp_redirect_to_non_palika"] != "True"
    out = pd.DataFrame({
        "pcode": base["pcode"],
        "osm_relation": base["osm_relation"].where(base["has_osm_boundary"] != "False"),
        "wikidata_qid": base["qid"],
        "enwiki_title": base["wp_title"].where(real_article),
        "name_official": base["official_name"],
        "name_ne": base["osm_name_ne"].fillna(base["wd_label_ne"]),
        "type": base["ref_type"],
        "district_qid": base["district_qid"],
        "district": base["district_name"],
        "province_qid": base["province_qid"],
        "province": base["province_name"],
        "wards_official": base["nso_wards"],
        "households": base["nso_households"],
        "wards_osm": base["osm_ward_count"],
        "area_km2": base["osm_area_km2"],
        "lat": base["osm_lat"],
        "lon": base["osm_lon"],
    })
    out = pd.concat([out, pops], axis=1)
    out["link_method"] = base["match_method"]
    out["link_confidence"] = base["confidence"]
    for col, s in (("errors_high", n_err), ("stale_high", n_stale), ("gaps_high", n_gap)):
        out[col] = out["pcode"].map(s).fillna(0).astype(int)
    return out


def _table(header, rows) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
            *["| " + " | ".join(str(v) for v in r) + " |" for r in rows], ""]


def summary_md(findings: pd.DataFrame, palikas: pd.DataFrame) -> str:
    high = findings[findings["confidence"] == "high"]
    by_check = (findings.groupby(["check", "source", "severity"]).agg(
        total=("finding_id", "size"), high=("confidence", lambda s: (s == "high").sum()))
        .reset_index().sort_values(["severity", "total"], ascending=[True, False]))
    disagreements = findings[findings["severity"].isin(["error", "stale", "variant"])]
    causes = disagreements.groupby(["cause", "confidence"]).size().unstack(fill_value=0)
    n = len(palikas)
    linked = palikas["wikidata_qid"].notna().sum()
    with_osm = palikas["osm_relation"].notna().sum()
    with_err = (palikas["errors_high"] > 0).sum()
    types = palikas["type"].value_counts()
    lines = [
        "# Day 4 summary: data-quality findings",
        "",
        "Generated by `python -m src.checks.run`. Rules and field definitions: `src/checks/rules.py`.",
        "Headline numbers use **high-confidence** findings only.",
        "",
        f"- findings: **{len(findings)}** ({len(high)} high confidence)",
        f"- palikas (official register, HDX COD-AB): {n}; with an OSM boundary: {with_osm}; "
        f"linked to Wikidata: {linked}",
        f"- palikas with at least one high-confidence **error**: **{with_err}** ({with_err / n:.0%})",
        f"- palikas with at least one high-confidence **stale** value: {(palikas['stale_high'] > 0).sum()}",
        f"- official types: {', '.join(f'{k} {v}' for k, v in types.items())}",
        "",
        "## Findings by check",
        "",
        *_table(["Check", "Source", "Severity", "Total", "High confidence"], by_check.values),
        "## Causes of disagreement (errors, stale values and spelling variants; RQ3)",
        "",
        *_table(["Cause", *causes.columns], [(c, *causes.loc[c].tolist()) for c in causes.index]),
    ]
    return "\n".join(lines)


def main() -> None:
    ctx = build_context()
    findings = run_rules(ctx)
    palikas = palika_table(ctx.base, findings)
    C.CLEAN.mkdir(parents=True, exist_ok=True)
    findings.to_csv(C.CLEAN / "findings.csv", index=False, encoding="utf-8")
    palikas.to_csv(C.CLEAN / "palikas.csv", index=False, encoding="utf-8")
    md = summary_md(findings, palikas)
    (C.CLEAN / "FINDINGS_SUMMARY.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
