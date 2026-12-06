from src.fixes.verify import is_current, number_present, wikidata_clause


def claim(q, rank="normal", end=False):
    c = {"mainsnak": {"datavalue": {"value": {"id": q}}}, "rank": rank}
    if end:
        c["qualifiers"] = {"P582": [{}]}
    return c


def test_end_time_or_deprecation_retires_a_statement():
    assert is_current([claim("Q1")], "Q1")
    assert not is_current([claim("Q1", end=True)], "Q1")
    assert not is_current([claim("Q1", rank="deprecated")], "Q1")


def test_preferred_rank_hides_normal_statements():
    claims = [claim("Q_old"), claim("Q_new", rank="preferred")]
    assert is_current(claims, "Q_new")
    assert not is_current(claims, "Q_old")


def test_district_fix_verified_only_when_both_clauses_hold():
    before = {"claims": {"P131": [claim("Q28612")]}, "redirected": False}
    after = {"claims": {"P131": [claim("Q28612", end=True), claim("Q53018063", rank="preferred")]},
             "redirected": False}
    for entity, expected in [(before, False), (after, True)]:
        ok = wikidata_clause(entity, "wd_not_current", ["P131", "Q28612"]) and \
            wikidata_clause(entity, "wd_current", ["P131", "Q53018063"])
        assert ok == expected


def test_label_and_redirect_clauses():
    e = {"labels": {"en": {"value": "Gaur"}}, "redirected": True}
    assert wikidata_clause(e, "wd_label_not", ["Rashtriya Yuva Shakti Sangathan"])
    assert wikidata_clause(e, "wd_redirect", [])


def test_number_present_with_or_without_commas():
    assert number_present("| population_total = 707,994", "707994")
    assert number_present("population 707994 people", "707994")
    assert not number_present("| population_total = 74,361", "707994")
