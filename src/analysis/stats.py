"""Day 5 - statistics for the research questions, from data/clean/ (Day 4 outputs).

RQ1  how common each kind of problem is (missing / duplicated / outdated / contradictory /
     untraceable), per source
RQ2  whether problem rates differ by province, palika type and population size:
     share of palikas with the outcome, 95% Wilson interval, chi-square test of independence,
     Cramer's V as effect size. Metropolitan and sub-metropolitan cities are merged into "city"
     (6 + 11 units are too few for a chi-square cell). When an expected cell count is below 5
     the chi-square approximation is unreliable, so the p-value used is a permutation p-value
     (outcome labels shuffled N_PERM times, fixed seed). All p-values are Holm-adjusted for the
     number of tests run.
RQ3  causes of disagreement (outdated / naming / wrong / ...) per source

Only high-confidence findings count. The unit is the official local level (753).

Outputs (data/clean/analysis/): rq1_problems.csv, rq2_rates.csv, rq2_tests.csv, rq3_causes.csv
Run:  python -m src.analysis.stats
"""

import math

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency

from src.common import config as C

ANALYSIS = C.CLEAN / "analysis"
Z = 1.959964  # 95%
N_PERM = 10_000
SEED = 2021

TYPE_GROUP = {"rural_municipality": "rural municipality", "municipality": "municipality",
              "sub_metropolitan_city": "city (metro + sub-metro)", "metropolitan_city": "city (metro + sub-metro)"}

# outcome -> (label, predicate on a findings frame)
OUTCOMES = {
    "any_error": ("at least one error", lambda f: f["severity"] == "error"),
    "any_stale": ("at least one out-of-date value", lambda f: f["severity"] == "stale"),
    "wikidata_problem": ("Wikidata error or out-of-date value",
                         lambda f: (f["source"] == "wikidata") & f["severity"].isin(["error", "stale"])),
    "wikipedia_problem": ("Wikipedia error or out-of-date value",
                          lambda f: (f["source"] == "wikipedia") & f["severity"].isin(["error", "stale"])),
    "osm_problem": ("OSM error or gap (excluding missing wikidata= tags)",
                    lambda f: (f["source"] == "osm") & f["severity"].isin(["error", "gap"])
                    & (f["check"] != "osm_no_wikidata_tag")),
    "wikidata_population_missing": ("no population on Wikidata",
                                    lambda f: (f["check"] == "population_missing") & (f["source"] == "wikidata")),
}

# RQ1 problem kinds, by check name
KINDS = {
    "missing": {"population_missing", "district_missing", "no_wikidata_item", "no_wikipedia_article",
                "osm_missing_boundary", "english_label_missing", "population_undated"},
    "duplicated": {"duplicate_item"},
    "outdated": {"population_outdated", "province_old_name", "district_pre2017", "wikipedia_link_is_redirect",
                 "vdc_item_with_palika_class",
                 "dissolved_but_current_class"},
    "contradictory": {"district_conflict", "type_conflict", "name_differs_from_official",
                      "population_differs_from_census", "ward_count_differs_from_official",
                      "osm_wrong_wikidata_tag", "wikipedia_link_to_other_topic", "boundary_differs_from_official"},
    "untraceable": {"district_unreferenced", "district_reference_wikipedia_only", "population_unreferenced",
                    "population_reference_wikipedia_only"},
}


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return math.nan, math.nan
    p = k / n
    denom = 1 + Z**2 / n
    centre = (p + Z**2 / (2 * n)) / denom
    half = Z * math.sqrt(p * (1 - p) / n + Z**2 / (4 * n**2)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def permutation_p(groups: pd.Series, outcome: pd.Series, observed: float) -> float:
    """Share of label shuffles with a chi-square statistic at least as large as observed."""
    rng = np.random.default_rng(SEED)
    codes = pd.factorize(groups)[0]
    y = outcome.to_numpy().astype(int)
    k = codes.max() + 1
    hits = 0
    for _ in range(N_PERM):
        yp = rng.permutation(y)
        table = np.stack([np.bincount(codes, weights=1 - yp, minlength=k),
                          np.bincount(codes, weights=yp, minlength=k)], axis=1)
        hits += chi2_contingency(table, correction=False)[0] >= observed - 1e-9
    return (hits + 1) / (N_PERM + 1)


def holm(pvalues: pd.Series) -> pd.Series:
    order = pvalues.sort_values().index
    m = len(pvalues)
    adjusted, running = {}, 0.0
    for i, idx in enumerate(order):
        running = max(running, min(1.0, (m - i) * pvalues[idx]))
        adjusted[idx] = running
    return pd.Series(adjusted).reindex(pvalues.index)


def load(palikas_csv=None, findings_csv=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Current audit by default; pass paths to analyse a snapshot (e.g. the pre-fix baseline)."""
    palikas = pd.read_csv(palikas_csv or C.CLEAN / "palikas.csv", encoding="utf-8")
    findings = pd.read_csv(findings_csv or C.CLEAN / "findings.csv", encoding="utf-8", dtype=str)
    high = findings[(findings["confidence"] == "high") & findings["pcode"].notna()]
    for name, (_, pred) in OUTCOMES.items():
        hit = set(high.loc[pred(high), "pcode"])
        palikas[name] = palikas["pcode"].isin(hit)
    palikas["type_group"] = palikas["type"].map(TYPE_GROUP)
    palikas["size"] = pd.qcut(palikas["population"], 3, labels=["small third", "middle third", "large third"])
    palikas["province"] = palikas["province"].str.replace(" Province", "", regex=False)
    return palikas, findings


def rq1(palikas: pd.DataFrame, findings: pd.DataFrame) -> pd.DataFrame:
    high = findings[findings["confidence"] == "high"]
    rows = []
    for kind, checks in KINDS.items():
        f = high[high["check"].isin(checks)]
        for source in ["wikidata", "wikipedia", "osm"]:
            fs = f[f["source"] == source]
            if fs.empty:
                continue
            n_pal = fs["pcode"].dropna().nunique()
            rows.append({"kind": kind, "source": source, "findings": len(fs), "palikas": n_pal,
                         "share_of_palikas": round(n_pal / len(palikas), 3)})
    return pd.DataFrame(rows)


def rq2(palikas: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    rates, tests = [], []
    for factor in ["province", "type_group", "size"]:
        for outcome, (label, _) in OUTCOMES.items():
            table = pd.crosstab(palikas[factor], palikas[outcome]).reindex(columns=[False, True], fill_value=0)
            for level, row in table.iterrows():
                n, k = int(row.sum()), int(row[True])
                lo, hi = wilson(k, n)
                rates.append({"factor": factor, "level": level, "outcome": outcome, "label": label,
                              "n": n, "k": k, "rate": round(k / n, 4), "ci_low": round(lo, 4), "ci_high": round(hi, 4)})
            if table[True].sum() == 0 or table[False].sum() == 0:
                continue
            chi2, p, dof, expected = chi2_contingency(table.values, correction=False)
            v = math.sqrt(chi2 / (table.values.sum() * (min(table.shape) - 1)))
            valid = bool(expected.min() >= 5)
            p_used = p if valid else permutation_p(palikas[factor], palikas[outcome], chi2)
            tests.append({"factor": factor, "outcome": outcome, "label": label, "chi2": round(chi2, 2), "dof": dof,
                          "cramers_v": round(v, 3), "min_expected": round(float(expected.min()), 1),
                          "p_method": "chi-square" if valid else "permutation", "p_value": p_used})
    tests = pd.DataFrame(tests)
    tests["p_holm"] = holm(tests["p_value"])
    tests["significant_5pct"] = tests["p_holm"] < 0.05
    return pd.DataFrame(rates), tests


def rq3(findings: pd.DataFrame) -> pd.DataFrame:
    f = findings[(findings["confidence"] == "high") & findings["severity"].isin(["error", "stale", "variant"])]
    t = f.groupby(["source", "cause"]).size().unstack(fill_value=0)
    t["total"] = t.sum(axis=1)
    return t.reset_index()


def analyse(palikas: pd.DataFrame, findings: pd.DataFrame) -> dict[str, pd.DataFrame]:
    rates, tests = rq2(palikas)
    return {"rq1_problems": rq1(palikas, findings), "rq2_rates": rates, "rq2_tests": tests,
            "rq3_causes": rq3(findings)}


def run() -> dict[str, pd.DataFrame]:
    palikas, findings = load()
    out = analyse(palikas, findings)
    ANALYSIS.mkdir(parents=True, exist_ok=True)
    for name, df in out.items():
        df.to_csv(ANALYSIS / f"{name}.csv", index=False, encoding="utf-8")
    out["palikas"] = palikas
    return out


def main() -> None:
    out = run()
    pd.set_option("display.width", 200)
    print(out["rq1_problems"].to_string(index=False))
    t = out["rq2_tests"].copy()
    t["p_value"] = t["p_value"].map(lambda p: f"{p:.2g}")
    t["p_holm"] = t["p_holm"].map(lambda p: f"{p:.2g}")
    print(t.to_string(index=False))
    print(out["rq3_causes"].to_string(index=False))


if __name__ == "__main__":
    main()
