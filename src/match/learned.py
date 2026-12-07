"""Learned entity matching: official local level <-> Wikidata item, with weak supervision.

The rule-based Linker (link.py) decides matches with hand-ordered passes. This module treats
matching as classification of candidate pairs and measures how well that can be done.

Candidates: for each of the 753 official units, every current Wikidata palika item in the same
district, plus items elsewhere (or with no district) whose name is similar (blocking on the
first letters of the name keys).

Former-VDC items are dropped as candidates when a same-named non-VDC item exists in the
district (the 2017 restructuring dissolved the VDCs).

Labels (weak supervision, no hand labelling): a pair is positive when an *independent* source
says so: the OSM boundary's wikidata= tag, or the Wikidata item's own OSM relation ID (P402).
Other candidates of a labelled unit are negatives. Boundaries whose tag this project edited
(fixes/fix_plan.csv) are left out, since those tags came from our own rules.

Features never use the label sources (no wikidata= tag, no P402, and not the OSM wikipedia=
tag, which mappers usually add together with wikidata=).

Evaluation: 5-fold cross-validation grouped by unit (a unit's candidates are never split
between train and test); pair-level ROC AUC, average precision and Brier score; unit-level
top-1 accuracy of a logistic regression (gradient boosting
as a comparison), against a baseline that picks the most similar name in the district.

Outputs (data/interim/): ml_candidates.csv (every candidate pair with features and the
model's probability), ml_vs_rules.csv; report/ML_MATCHING.md (evaluation and comparison with the rule-based links).

Run:  python -m src.match.learned
"""

import math
from difflib import SequenceMatcher

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.common import config as C
from src.match.link import load_inputs, prepare_osm, prepare_wikidata

SEED = 2021
FOLDS = 5
BLOCK = 3  # national candidates share the first BLOCK letters of a name key
MIN_SIM_ELSEWHERE = 0.6

FEATURES = ["sim_best", "sim_latin", "sim_nepali", "exact_key", "prefix_key", "len_ratio",
            "same_district", "item_no_district", "item_old_district",
            "type_agrees", "item_no_type", "item_multi_type", "item_is_vdc",
            "log_sitelinks", "log_statements", "has_enwiki",
            "sim_rank", "sim_margin", "rank_in_district", "margin_in_district", "n_in_district"]
# +1: more of it can only raise the match score; -1: can only lower it; 0: free
MONOTONE = {"sim_best": 1, "sim_latin": 1, "sim_nepali": 1, "exact_key": 1, "prefix_key": 1, "same_district": 1,
            "type_agrees": 1, "sim_rank": -1, "sim_margin": 1, "rank_in_district": -1, "margin_in_district": 1}


# ------------------------------------------------------------------ string features
def _ratio(a: str, b: str) -> float:
    short, long_ = sorted((a, b), key=len)
    if len(short) >= 4 and long_.startswith(short):
        return max(0.9, SequenceMatcher(None, a, b).ratio())
    return SequenceMatcher(None, a, b).ratio()


def _best(xs: set, ys: set) -> float:
    return max((_ratio(a, b) for a in xs for b in ys), default=0.0)


def name_features(u: pd.Series, w: pd.Series) -> dict:
    latin_u, latin_w = u["lat_keys"] | u["rom_keys"], w["lat_keys"] | w["rom_keys"]
    sim_latin, sim_ne = _best(latin_u, latin_w), _best(u["ne_keys"], w["ne_keys"])
    shared = (latin_u & latin_w) | (u["ne_keys"] & w["ne_keys"])
    prefix = any(len(min(a, b, key=len)) >= 4 and max(a, b, key=len).startswith(min(a, b, key=len))
                 for a in latin_u for b in latin_w)
    lens = [len(k) for k in latin_u], [len(k) for k in latin_w]
    len_ratio = min(max(lens[0], default=0), max(lens[1], default=0)) / max(max(lens[0], default=1),
                                                                         max(lens[1], default=1), 1)
    return {"sim_best": max(sim_latin, sim_ne), "sim_latin": sim_latin, "sim_nepali": sim_ne,
            "exact_key": int(bool(shared)), "prefix_key": int(prefix), "len_ratio": len_ratio}


# ------------------------------------------------------------------ candidates
def prepare(units: pd.DataFrame, wd: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    u = prepare_osm(units.assign(wikipedia=None))  # wikipedia= is a label-adjacent signal: not used
    u = u.set_index("osm_relation", drop=False)
    w = wd[wd["looks_dissolved"].astype(str) != "True"]
    w = prepare_wikidata(w).set_index("qid", drop=False)
    return u, w


def _blocks(keys: set) -> set:
    return {k[:BLOCK] for k in keys if len(k) >= BLOCK}


def candidates(u: pd.DataFrame, w: pd.DataFrame) -> pd.DataFrame:
    by_district = w.groupby("district_qid").groups
    w_blocks = {q: _blocks(r["lat_keys"] | r["rom_keys"]) | _blocks(r["ne_keys"]) for q, r in w.iterrows()}
    index: dict[str, set] = {}
    for q, bs in w_blocks.items():
        for b in bs:
            index.setdefault(b, set()).add(q)
    rows = []
    for rel, ur in u.iterrows():
        same = set(by_district.get(ur["district_qid"], []))
        near = set().union(*(index.get(b, set()) for b in _blocks(ur["lat_keys"] | ur["rom_keys"])
                             | _blocks(ur["ne_keys"]))) - same
        for q in same | near:
            f = name_features(ur, w.loc[q])
            if q in near and f["sim_best"] < MIN_SIM_ELSEWHERE:
                continue
            rows.append({"osm_relation": rel, "pcode": ur.get("pcode"), "qid": q, **f})
    return pd.DataFrame(rows)


def add_context_features(c: pd.DataFrame, u: pd.DataFrame, w: pd.DataFrame) -> pd.DataFrame:
    wi, ui = w.loc[c["qid"]], u.loc[c["osm_relation"]]
    types = wi["current_types"].fillna("").str.split("|")
    c = c.assign(
        same_district=(wi["district_qid"].to_numpy() == ui["district_qid"].to_numpy()).astype(int),
        item_no_district=wi["district_qid"].isna().to_numpy().astype(int),
        item_old_district=wi["noncanonical_district_links"].notna().to_numpy().astype(int),
        type_agrees=[int(t in ts) for t, ts in zip(ui["official_type"], types, strict=True)],
        item_no_type=types.map(lambda ts: int(ts == [""])).to_numpy(),
        item_multi_type=types.map(lambda ts: int(len([t for t in ts if t]) > 1)).to_numpy(),
        item_is_vdc=(wi["is_vdc"].astype(str) == "True").to_numpy().astype(int),
        log_sitelinks=np.log1p(wi["n_sitelinks"].to_numpy()),
        log_statements=np.log1p(wi["n_statements"].to_numpy()),
        has_enwiki=wi["enwiki_title"].notna().to_numpy().astype(int),
    )
    return c


def add_rank_features(c: pd.DataFrame) -> pd.DataFrame:
    c = c.copy()
    g = c.groupby("osm_relation")["sim_best"]
    c["sim_rank"] = g.rank(ascending=False, method="min")
    second = g.transform(lambda s: s.nlargest(2).iloc[-1] if len(s) > 1 else 0.0)
    top = g.transform("max")
    c["sim_margin"] = np.where(c["sim_best"] >= top, c["sim_best"] - second, c["sim_best"] - top)
    # the same within the unit's own district (same-named places elsewhere do not create ties)
    sd = c[c["same_district"] == 1].groupby("osm_relation")["sim_best"]
    c["rank_in_district"] = sd.rank(ascending=False, method="min").reindex(c.index).fillna(99)
    top_d = sd.transform("max").reindex(c.index)
    second_d = sd.transform(lambda s: s.nlargest(2).iloc[-1] if len(s) > 1 else 0.0).reindex(c.index)
    c["margin_in_district"] = np.where(c["same_district"] == 1,
                                       np.where(c["sim_best"] >= top_d, c["sim_best"] - second_d, c["sim_best"] - top_d),
                                       -1.0)
    c["n_in_district"] = c.groupby("osm_relation")["same_district"].transform("sum")
    return c


# ------------------------------------------------------------------ labels
def weak_labels(u: pd.DataFrame, w: pd.DataFrame, links: pd.DataFrame, edited: set[str]) -> dict[str, str]:
    """osm_relation -> qid from independent evidence: the OSM wikidata= tag or the item's P402."""
    tag = links.set_index("osm_relation")["osm_wikidata_tag"].dropna()
    p402 = {}
    for q, rels in w["osm_relation_link"].dropna().items():
        for rel in str(rels).split("|"):
            p402.setdefault(rel, set()).add(q)
    labels = {}
    for rel in u.index:
        if rel in edited:
            continue
        votes = set()
        if rel in tag.index and tag[rel] in w.index:
            votes.add(tag[rel])
        votes |= {q for q in p402.get(rel, set()) if q in w.index}
        if len(votes) == 1:  # skip the rare case where the two sources disagree
            labels[rel] = votes.pop()
    return labels


def prune_vdc(c: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Domain rule: the 2017 restructuring dissolved the VDCs, so a former-VDC item is not a
    candidate when a non-VDC item with the same name key exists in the unit's district. (Many
    OSM tags still point at the VDC item because they predate the palika item; left in, those
    labels teach the model that the VDC item is the right answer.)"""
    rival = c[(c["item_is_vdc"] == 0) & (c["same_district"] == 1) & (c["exact_key"] == 1)]["osm_relation"]
    drop = (c["item_is_vdc"] == 1) & c["osm_relation"].isin(set(rival))
    return c[~drop].reset_index(drop=True), int(drop.sum())


# ------------------------------------------------------------------ model
def model(kind: str = "logistic"):
    if kind == "logistic":
        return make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000))
    return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_leaf_nodes=15,
                                         min_samples_leaf=10, l2_regularization=1.0, random_state=SEED,
                                         monotonic_cst=[MONOTONE.get(f, 0) for f in FEATURES])


def top1(df: pd.DataFrame, score: str) -> float:
    best = df.loc[df.groupby("osm_relation")[score].idxmax()]
    return float(best["y"].mean())


def cross_validate(lab: pd.DataFrame, kind: str = "logistic") -> tuple[pd.DataFrame, dict]:
    lab = lab.copy()
    lab["p_cv"] = np.nan
    for train, test in GroupKFold(n_splits=FOLDS).split(lab, lab["y"], groups=lab["osm_relation"]):
        m = model(kind).fit(lab.iloc[train][FEATURES], lab.iloc[train]["y"])
        lab.iloc[test, lab.columns.get_loc("p_cv")] = m.predict_proba(lab.iloc[test][FEATURES])[:, 1]
    pred = lab["p_cv"] >= 0.5
    tp = int((pred & (lab["y"] == 1)).sum())
    base = lab.assign(base=lab["sim_best"] + lab["same_district"])  # most similar name, same district first
    metrics = {
        "units": lab["osm_relation"].nunique(), "pairs": len(lab), "positives": int(lab["y"].sum()),
        "roc_auc": roc_auc_score(lab["y"], lab["p_cv"]),
        "average_precision": average_precision_score(lab["y"], lab["p_cv"]),
        "brier": brier_score_loss(lab["y"], lab["p_cv"]),
        "precision_at_0.5": tp / max(int(pred.sum()), 1), "recall_at_0.5": tp / int(lab["y"].sum()),
        "top1_model": top1(lab, "p_cv"), "top1_baseline": top1(base, "base"),
    }
    return lab, metrics


def wilson_low(k: int, n: int, z: float = 1.959964) -> float:
    p = k / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def summary_md(metrics: dict, boost: dict, importance: pd.Series, compare: dict, notes: dict) -> str:
    m = metrics
    n_units = m["units"]
    k_model, k_base, k_boost = (round(x * n_units) for x in (m["top1_model"], m["top1_baseline"], boost["top1_model"]))
    lines = [
        "# Learned entity matching (weak supervision)", "",
        "Generated by `python -m src.match.learned`. Labels come from independent evidence (OSM `wikidata=` tags "
        "and Wikidata's own OSM relation IDs), never from the rules; boundaries whose tags this project edited "
        "are excluded. Features use no label source. Model: logistic regression on standardised features.", "",
        f"Candidate pairs: {notes['pairs']} for {notes['units']} local levels. Former-VDC items removed as "
        f"candidates because a same-named non-VDC item exists in the district: {notes['pruned']}. "
        f"Labelled local levels: {notes['labelled']} ({notes['label_not_candidate']} dropped because the "
        "labelled item was not a candidate, mostly old VDC items).", "",
        "## Cross-validated quality (5 folds, grouped by local level)", "",
        "| Metric | Value |", "|---|---|",
        f"| labelled local levels / candidate pairs / positives | {n_units} / {m['pairs']} / {m['positives']} |",
        f"| ROC AUC (pairs) | {m['roc_auc']:.3f} |",
        f"| average precision (pairs) | {m['average_precision']:.3f} |",
        f"| Brier score (pairs) | {m['brier']:.4f} |",
        f"| precision / recall at p >= 0.5 | {m['precision_at_0.5']:.3f} / {m['recall_at_0.5']:.3f} |",
        f"| top-1 accuracy, logistic regression | {k_model}/{n_units} = {m['top1_model']:.1%} "
        f"(95% lower bound {wilson_low(k_model, n_units):.1%}) |",
        f"| top-1 accuracy, gradient boosting (comparison) | {k_boost}/{n_units} = {boost['top1_model']:.1%} |",
        f"| top-1 accuracy, baseline (most similar name in district) | {k_base}/{n_units} = {m['top1_baseline']:.1%} |",
        "", "## What the model relies on (permutation importance, drop in average precision)", "",
        "| Feature | Importance |", "|---|---|",
        *[f"| {f} | {v:.3f} |" for f, v in importance.items()],
        "", "## Against the rule-based links (all 753 local levels)", "",
        "| | Count |", "|---|---|",
        *[f"| {k} | {v} |" for k, v in compare.items()],
        "",
        "Caveats: labelled local levels are those whose mappers added a Wikidata tag, which may be easier cases "
        "than average; the accuracy above is an estimate for that population. With about a hundred labelled "
        "units, a perfect score is compatible with a true accuracy as low as the lower bound shown.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    from sklearn.inspection import permutation_importance

    units, wd = load_inputs()
    u, w = prepare(units, wd)
    links = pd.read_csv(C.INTERIM / "palika_links.csv", dtype=str)
    plan = pd.read_csv(C.ROOT / "fixes" / "fix_plan.csv", dtype=str)
    edited = set(plan.loc[plan["platform"] == "osm", "target"].str.removeprefix("relation/"))

    c, pruned = prune_vdc(add_context_features(candidates(u, w), u, w))
    c = add_rank_features(c)
    labels = weak_labels(u, w, links, edited)
    c["label_qid"] = c["osm_relation"].map(labels)
    lab = c[c["label_qid"].notna()].assign(y=lambda d: (d["qid"] == d["label_qid"]).astype(int))
    has_pos = lab.groupby("osm_relation")["y"].transform("sum") == 1
    not_candidate = lab.loc[~has_pos, "osm_relation"].nunique()
    lab = lab[has_pos]  # label must be among the candidates
    _, boost = cross_validate(lab, "boosting")
    lab, metrics = cross_validate(lab, "logistic")

    final = model().fit(lab[FEATURES], lab["y"])
    imp = permutation_importance(final, lab[FEATURES], lab["y"], scoring="average_precision",
                                 n_repeats=10, random_state=SEED)
    importance = pd.Series(imp.importances_mean, index=FEATURES).sort_values(ascending=False).head(8)
    c["p_match"] = final.predict_proba(c[FEATURES])[:, 1]

    best = c.loc[c.groupby("osm_relation")["p_match"].idxmax(), ["osm_relation", "qid", "p_match"]]
    best = best.rename(columns={"qid": "model_qid"})
    cmp = links[["osm_relation", "official_name", "qid", "match_method", "confidence"]].merge(
        best, on="osm_relation", how="left")
    rule_p = c.set_index(["osm_relation", "qid"])["p_match"]
    cmp["p_rule_link"] = [rule_p.get((r, q), np.nan) for r, q in zip(cmp["osm_relation"], cmp["qid"], strict=True)]
    exact = cmp[cmp["match_method"] == "name_same_district"]
    review = cmp[cmp["confidence"] == "needs_review"]
    agree = cmp["qid"].notna() & (cmp["qid"] == cmp["model_qid"])
    compare = {
        "rule link and model's top candidate agree": int(agree.sum()),
        "disagree": int((cmp["qid"].notna() & cmp["model_qid"].notna() & ~agree).sum()),
        f"exact same-district name links ({len(exact)}): model gives p >= 0.5": int((exact["p_rule_link"] >= 0.5).sum()),
        "rule links marked needs_review": len(review),
        "... of which the model confirms with p >= 0.9": int((review["p_rule_link"] >= 0.9).sum()),
        "... of which the model doubts (p < 0.5)": int((review["p_rule_link"] < 0.5).sum()),
    }
    notes = {"pairs": len(c), "units": c["osm_relation"].nunique(), "pruned": pruned,
             "labelled": len(labels), "label_not_candidate": not_candidate}
    c.drop(columns=["label_qid"]).merge(lab[["osm_relation", "qid", "y", "p_cv"]], on=["osm_relation", "qid"],
                                         how="left").to_csv(C.INTERIM / "ml_candidates.csv", index=False,
                                                            encoding="utf-8")
    cmp.to_csv(C.INTERIM / "ml_vs_rules.csv", index=False, encoding="utf-8")
    md = summary_md(metrics, boost, importance, compare, notes)
    (C.ROOT / "report" / "ML_MATCHING.md").write_text(md, encoding="utf-8")
    print(md)
    dis = cmp[cmp["qid"].notna() & cmp["model_qid"].notna() & ~agree]
    print(dis[["official_name", "qid", "model_qid", "p_match", "p_rule_link"]].to_string())


if __name__ == "__main__":
    main()
