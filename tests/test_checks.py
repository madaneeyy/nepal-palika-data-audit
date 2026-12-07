import pandas as pd
import pytest

from src.checks.rules import Context, reference_type, resolve_province, run_rules
from src.ingest.wikidata_refs import ref_class, statements_table
from src.transform.parse_osm import ward_name_parts

PROVINCES = pd.DataFrame(
    [("P1", "Koshi Province"), ("P2", "Madhesh Province"), ("P3", "Bagamati Province"), ("P5", "Lumbini Province")],
    columns=["province_qid", "province_name"],
)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Lumbini", ("P5", False)),
        ("Bagmati Province", ("P3", False)),  # OSM spells it Bagamati
        ("Province No. 1", ("P1", True)),  # pre-2023 numbered name
        ("Madhesh Pradesh", ("P2", False)),
        ("Province", (None, False)),
    ],
)
def test_resolve_province(text, expected):
    assert resolve_province(text, PROVINCES) == expected


def test_reference_type_needs_two_agreeing_votes():
    r = pd.Series({"osm_type_from_ne": "rural_municipality", "wd_current_types": "rural_municipality",
                   "wp_type": "municipality"})
    assert reference_type(r) == ("rural_municipality", 2)
    tie = pd.Series({"osm_type_from_ne": "rural_municipality", "wp_type": "municipality"})
    assert reference_type(tie)[0] is None
    # several current Wikidata classes don't vote
    multi = pd.Series({"wd_current_types": "municipality|sub_metropolitan_city", "wp_type": "municipality"})
    assert reference_type(multi)[0] is None


def test_ward_name_parts():
    assert ward_name_parts("Tinau-01", None) == ("tinau", 1)
    assert ward_name_parts("Kalika Ward No. 3", None) == ("kalika", 3)
    assert ward_name_parts("Bheri-1", "¹")[1] == 1  # superscript tag ignored, number from the name


def test_reference_classes():
    assert ref_class(set()) == "none"
    assert ref_class({"P143", "P813"}) == "imported"
    assert ref_class({"P143", "P248"}) == "sourced"
    rows = [
        {"item": "Q1", "prop": "P131", "st": "s1", "value": "Q9", "refProp": "http://www.wikidata.org/prop/reference/P143"},
        {"item": "Q1", "prop": "P131", "st": "s1", "value": "Q9", "refProp": "http://www.wikidata.org/prop/reference/P813"},
        {"item": "Q1", "prop": "P1082", "st": "s2", "value": "100"},
    ]
    t = statements_table(rows).set_index("statement")
    assert t.at["s1", "ref_class"] == "imported" and t.at["s2", "ref_class"] == "none"


def make_context() -> Context:
    common = {"province_qid": "P5", "province_name": "Lumbini Province", "osm_ward_count_method": "name"}
    base = pd.DataFrame([
        # Wikidata puts it in Syangja; OSM geometry and Wikipedia say Kapilvastu
        {**common, "osm_relation": "1", "osm_name": "Bijayanagar", "pcode": "NP0549401",
         "official_name": "Bijaynagar", "official_type": "rural_municipality", "district_qid": "DK", "district_name": "Kapilvastu",
         "qid": "Q1", "confidence": "needs_review", "match_method": "fuzzy_other_district", "similarity": "0.9",
         "wd_label_en": "Bijaynagar", "wd_district_qid": "DS", "wd_district_name": "Syangja",
         "wd_district_links": "1", "wd_current_types": "rural_municipality", "osm_type_from_ne": "rural_municipality",
         "wp_title": "Bijaynagar", "wp_district_qid": "DK", "wp_district_resolved_by": "title",
         "wp_type": "rural_municipality", "wp_population": "31024", "wp_population_year": "2011",
         "wp_province_text": "Province No. 5", "osm_ward_count": "7", "osm_ward_max": "7", "wp_wards": "7",
         "wp_wards_from": "infobox", "osm_wikidata_tag": None},
        # clean except a ward conflict where OSM's ward numbering is complete
        {**common, "osm_relation": "2", "osm_name": "Tilottama", "pcode": "NP0548201",
         "official_name": "Tilottama", "official_type": "municipality", "district_qid": "DR", "district_name": "Rupandehi",
         "qid": "Q2", "confidence": "high", "match_method": "osm_wikidata_tag",
         "wd_label_en": "Tilottama", "wd_district_qid": "DR", "wd_district_links": "1",
         "wd_current_types": "municipality", "osm_type_from_ne": "municipality", "wd_population": "149657",
         "wd_population_date": "2021-01-01", "wp_title": "Tilottama", "wp_district_qid": "DR",
         "wp_district_resolved_by": "title", "wp_type": "municipality", "wp_population": "149657",
         "wp_population_year": "2021", "osm_ward_count": "17", "osm_ward_max": "17", "wp_wards": "20",
         "wp_wards_from": "infobox", "osm_wikidata_tag": "Q2", "osm_tag_status": "agrees",
         "nso_population": "149657", "nso_wards": "17"},
        # official local level with no OSM boundary and no Wikidata item
        {**common, "osm_relation": "hdx:NP0557401", "has_osm_boundary": "False", "pcode": "NP0557401",
         "official_name": "Duduwa", "official_type": "rural_municipality", "district_qid": "DB",
         "district_name": "Banke"},
        # Wikidata label is a different name than the official one
        {**common, "osm_relation": "4", "osm_name": "Gaur", "pcode": "NP0232301", "official_name": "Gaur",
         "official_type": "municipality", "district_qid": "DR", "district_name": "Rautahat", "qid": "Q4",
         "confidence": "high", "match_method": "osm_wikidata_tag", "wd_label_en": "Rashtriya Yuva Shakti Sangathan",
         "wd_district_qid": "DR", "wd_district_links": "1", "wd_current_types": "municipality",
         "osm_wikidata_tag": "Q4", "osm_tag_status": "agrees", "osm_name_ne": "गौर नगरपालिका",
         "wd_label_ne": "गौर नगरपालिका",
         # a 2021 figure with an extra digit (Bardibas: 707,994 vs 74,361), and OSM missing two wards
         "wp_title": "Gaur, Nepal", "wp_district_qid": "DR", "wp_district_resolved_by": "title",
         "wp_population": "707994", "wp_population_year": "2021", "nso_population": "74361",
         "osm_ward_count": "7", "nso_wards": "9"},
    ])
    refs = pd.DataFrame([("Q2", "P131", "DR", "s1", "sourced", "P248"), ("Q2", "P1082", "149657", "s2", "sourced", "P248"),
                         ("Q1", "P131", "DS", "s3", "imported", "P143")],
                        columns=["qid", "property", "value", "statement", "ref_class", "ref_props"])
    return Context(
        base=base,
        status=pd.DataFrame(columns=["qid", "label_en", "label_ne", "district_qid", "district_name", "status",
                                     "osm_relation", "match_method", "confidence", "duplicate_of"]),
        wikidata=pd.DataFrame(columns=["qid", "label_en", "looks_dissolved", "current_types"]),
        references=refs, district_items={"DK", "DS", "DR"}, provinces=PROVINCES.assign(province_qid=["P1", "P2", "P3", "P5"]),
        review_districts=set(), district_tag_fixes={}, district_names={},
    )


@pytest.fixture(scope="module")
def findings():
    return run_rules(make_context()).set_index(["osm_relation", "check", "source"])


def test_district_conflict_is_high_confidence_when_wikipedia_agrees_with_osm(findings):
    f = findings.loc[("1", "district_conflict", "wikidata")]
    assert (f["confidence"], f["cause"], f["value"], f["expected"]) == ("high", "wrong", "DS", "DK")


def test_stale_values_and_gaps(findings):
    assert findings.loc[("1", "province_old_name", "wikipedia"), "severity"] == "stale"
    assert findings.loc[("1", "population_outdated", "wikipedia"), "cause"] == "outdated"
    assert findings.loc[("1", "population_missing", "wikidata"), "severity"] == "gap"
    assert findings.loc[("1", "district_reference_wikipedia_only", "wikidata"), "severity"] == "gap"
    assert ("1", "osm_no_wikidata_tag", "osm") in findings.index


def test_ward_counts_against_official(findings):
    f = findings.loc[("2", "ward_count_differs_from_official", "wikipedia")]
    assert (f["confidence"], f["value"], f["expected"]) == ("high", 20, 17)
    osm = findings.loc[("4", "ward_count_differs_from_official", "osm")]
    assert (osm["severity"], osm["cause"]) == ("gap", "missing")


def test_population_against_census(findings):
    f = findings.loc[("4", "population_differs_from_census", "wikipedia")]
    assert (f["cause"], f["value"], f["expected"]) == ("wrong", 707994, 74361)
    assert ("2", "population_differs_from_census", "wikipedia") not in findings.index  # exact match


def test_clean_palika_has_no_other_findings(findings):
    checks = {c for rel, c, _ in findings.index if rel == "2"}
    assert checks == {"ward_count_differs_from_official"}


def test_official_unit_without_osm_boundary(findings):
    assert ("hdx:NP0557401", "osm_missing_boundary", "osm") in findings.index
    assert ("hdx:NP0557401", "no_wikidata_item", "wikidata") in findings.index
    assert ("hdx:NP0557401", "osm_no_wikidata_tag", "osm") not in findings.index


def test_names_checked_against_official(findings):
    variant = findings.loc[("1", "name_spelling_differs", "osm")]
    assert (variant["severity"], variant["cause"], variant["expected"]) == ("variant", "naming", "Bijaynagar")
    wrong = findings.loc[("4", "name_differs_from_official", "wikidata")]
    assert (wrong["severity"], wrong["value"]) == ("error", "Rashtriya Yuva Shakti Sangathan")


def test_official_type_codes():
    from src.transform.parse_hdx import unit_type
    assert [unit_type(c) for c in ("NP0101301", "NP0101401", "NP0234597", "NP0301101", "x")] == [
        "municipality", "rural_municipality", "protected_area", "metropolitan_city", None]


def test_vdc_item_with_palika_class_is_not_a_duplicate():
    from src.checks.rules import check_items

    ctx = make_context()
    ctx.status = pd.DataFrame([
        ("Q30", "Rambha", None, "DR", "Ramechhap", "duplicate", None, "name_same_district", "high", "Q31"),
        ("Q32", "Sotang", None, "DR", "Ramechhap", "duplicate", None, "name_same_district", "high", "Q33"),
    ], columns=ctx.status.columns)
    ctx.wikidata = pd.DataFrame([("Q30", "Rambha", "False", "rural_municipality", "True"),
                                 ("Q32", "Sotang", "False", "rural_municipality", "False")],
                                columns=["qid", "label_en", "looks_dissolved", "current_types", "is_vdc"])
    got = {(f["check"], f["qid"]) for f in check_items(ctx)}
    assert got == {("vdc_item_with_palika_class", "Q30"), ("duplicate_item", "Q32")}


def test_osm_nepali_name_of_another_palika_in_the_district():
    from src.checks.rules import check_osm_name_ne

    ctx = make_context()
    row = {"district_qid": "DB", "district_name": "Bara", "confidence": "high"}
    ctx.base = pd.DataFrame([
        # Bishrampur's boundary carried Karaiyamai's Nepali name
        {**row, "osm_relation": "10", "official_name": "Bishrampur", "osm_name_ne": "करैयामाई गाउँपालिका",
         "osm_name_tag": "करैयामाई गाउँपालिका", "wd_label_ne": "विश्रामपुर गाउँपालिका"},
        # name= in Latin script is not compared
        {**row, "osm_relation": "14", "official_name": "Devtal", "osm_name_tag": "Karaiyamai",
         "wd_label_ne": "देवताल गाउँपालिका"},
        {**row, "osm_relation": "11", "official_name": "Karaiyamai", "osm_name_ne": "करैयामाई गाउँपालिका",
         "wd_label_ne": "करैयामाई गाउँपालिका"},
        # a different Nepali name that is no other palika's: not this check's business
        {**row, "osm_relation": "12", "official_name": "Pheta", "osm_name_ne": "फेटा", "wd_label_ne": "फेटा गाउँपालिका"},
        # same name in another district: not flagged
        {**row, "district_qid": "DX", "osm_relation": "13", "official_name": "Other",
         "osm_name_ne": "करैयामाई गाउँपालिका", "wd_label_ne": "अर्को गाउँपालिका"},
    ])
    got = check_osm_name_ne(ctx)
    assert [(f["osm_relation"], f["field"]) for f in got] == [("10", "name:ne"), ("10", "name")]
    assert {f["expected"] for f in got} == {"विश्रामपुर गाउँपालिका"}
    assert "Karaiyamai" in got[0]["note"]
