"""Learned matcher: candidate pruning, weak labels, rank features, evaluation helpers."""

import numpy as np
import pandas as pd
import pytest

from src.match.learned import (
    FEATURES,
    add_rank_features,
    cross_validate,
    prune_vdc,
    top1,
    weak_labels,
    wilson_low,
)


def pairs(rows):
    return pd.DataFrame(rows, columns=["osm_relation", "qid", "sim_best", "same_district", "exact_key", "item_is_vdc"])


def test_prune_vdc_drops_vdc_only_when_a_same_named_palika_item_exists():
    c = pairs([
        ("1", "Qvdc", 1.0, 1, 1, 1),   # dropped: non-VDC rival with the same name in the district
        ("1", "Qpal", 1.0, 1, 1, 0),
        ("2", "Qvdc2", 1.0, 1, 1, 1),  # kept: the only exact match is the VDC item
        ("2", "Qother", 0.4, 1, 0, 0),
        ("3", "Qvdc3", 1.0, 1, 1, 1),  # kept: the rival is in another district
        ("3", "Qfar", 1.0, 0, 1, 0),
    ])
    kept, n = prune_vdc(c)
    assert n == 1
    assert set(kept["qid"]) == {"Qpal", "Qvdc2", "Qother", "Qvdc3", "Qfar"}


def test_rank_features_ignore_same_named_places_in_other_districts():
    c = pairs([
        ("1", "Qa", 1.0, 1, 1, 0),
        ("1", "Qb", 0.5, 1, 0, 0),
        ("1", "Qelsewhere", 1.0, 0, 1, 0),  # a tie overall, but not inside the district
    ])
    r = add_rank_features(c).set_index("qid")
    assert r.loc["Qa", "sim_rank"] == 1 and r.loc["Qelsewhere", "sim_rank"] == 1
    assert r.loc["Qa", "rank_in_district"] == 1 and r.loc["Qa", "margin_in_district"] == pytest.approx(0.5)
    assert r.loc["Qb", "margin_in_district"] == pytest.approx(-0.5)
    assert r.loc["Qelsewhere", "rank_in_district"] == 99 and r.loc["Qelsewhere", "margin_in_district"] == -1.0
    assert (r["n_in_district"] == 2).all()


def test_weak_labels_use_tag_or_p402_skip_conflicts_and_edited():
    u = pd.DataFrame(index=["1", "2", "3", "4", "5"])
    w = pd.DataFrame({"osm_relation_link": ["2", None, "3", "4"]}, index=["Qa", "Qb", "Qc", "Qd"])
    links = pd.DataFrame({"osm_relation": ["1", "3", "4", "5"], "osm_wikidata_tag": ["Qa", "Qb", "Qd", "Qgone"]})
    labels = weak_labels(u, w, links, edited={"4"})
    assert labels == {"1": "Qa", "2": "Qa"}  # 3: tag and P402 disagree; 4: edited by us; 5: item not current


def test_wilson_lower_bound():
    assert wilson_low(108, 108) == pytest.approx(0.9657, abs=1e-3)
    assert 0 < wilson_low(5, 10) < 0.5


def test_cross_validation_on_separable_synthetic_pairs():
    rng = np.random.default_rng(0)
    rows = []
    for unit in range(40):
        for k in range(4):
            y = int(k == 0)
            f = {name: rng.normal() * 0.1 for name in FEATURES}
            f["sim_best"] = 0.95 if y else rng.uniform(0.2, 0.6)
            f["same_district"] = 1
            rows.append({"osm_relation": str(unit), "qid": f"Q{unit}_{k}", "y": y, **f})
    lab, m = cross_validate(pd.DataFrame(rows), "logistic")
    assert m["units"] == 40 and m["positives"] == 40
    assert m["top1_model"] == 1.0 and top1(lab, "p_cv") == 1.0
    assert lab["p_cv"].notna().all()
