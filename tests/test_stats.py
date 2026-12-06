import math

import pandas as pd
import pytest

from src.analysis.stats import holm, permutation_p, wilson


def test_wilson_known_values():
    lo, hi = wilson(5, 10)
    assert lo == pytest.approx(0.2366, abs=1e-4)
    assert hi == pytest.approx(0.7634, abs=1e-4)
    lo, hi = wilson(0, 10)  # never below 0, upper bound still informative
    assert lo == 0.0
    assert hi == pytest.approx(0.2775, abs=1e-4)
    assert all(math.isnan(x) for x in wilson(0, 0))


def test_holm_adjustment_is_monotone_and_capped():
    p = pd.Series({"a": 0.01, "b": 0.04, "c": 0.03, "d": 0.5})
    adj = holm(p)
    assert adj["a"] == pytest.approx(0.04)  # 4 * 0.01
    assert adj["c"] == pytest.approx(0.09)  # 3 * 0.03
    assert adj["b"] == pytest.approx(0.09)  # 2 * 0.04 = 0.08, raised to keep order
    assert adj["d"] == pytest.approx(0.5)
    assert list(adj.index) == list(p.index)


def test_permutation_p_separates_signal_from_noise():
    from scipy.stats import chi2_contingency

    groups = pd.Series(["x"] * 30 + ["y"] * 30)
    strong = pd.Series([True] * 25 + [False] * 5 + [True] * 5 + [False] * 25)
    none = pd.Series([True, False] * 30)
    for outcome, expect_small in [(strong, True), (none, False)]:
        table = pd.crosstab(groups, outcome).values
        chi2 = chi2_contingency(table, correction=False)[0]
        p = permutation_p(groups, outcome, chi2)
        assert (p < 0.01) == expect_small
