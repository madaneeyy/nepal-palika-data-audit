"""Linker behaviour on a tiny synthetic Nepal (two districts, five boundaries)."""

import pandas as pd
import pytest

from src.match.link import Linker
from src.transform.text import nepali_key, roman_key, romanize

OSM_COLS = ["osm_relation", "name", "name_en", "name_ne", "wikidata", "wikipedia",
            "district_qid", "district_name", "province_qid", "province_name"]
WD_COLS = ["qid", "label_en", "label_ne", "enwiki_title", "district_qid", "district_name",
           "osm_relation_link", "n_sitelinks", "n_statements", "looks_dissolved"]

OSM = pd.DataFrame([
    # tagged with the QID of a palika in another district: a wrong tag, must not be trusted
    ("1", "Khandadevi", None, None, "Q10", None, "DR", "Ramechhap", "P3", "Bagmati"),
    ("2", "Bigu", None, None, None, None, "DD", "Dolakha", "P3", "Bagmati"),
    ("3", "Bijayanagar", None, None, None, None, "DK", "Kapilvastu", "P5", "Lumbini"),
    ("4", "Rambha", None, None, None, None, "DR", "Ramechhap", "P3", "Bagmati"),
    ("5", "Sotang", None, None, None, None, "DR", "Ramechhap", "P3", "Bagmati"),
], columns=OSM_COLS)

WD = pd.DataFrame([
    ("Q10", "Bigu", "बिगु", "Bigu", "DD", "Dolakha", None, "9", "20", "False"),
    ("Q11", "Khandadevi Rural Municipality", None, None, "DR", "Ramechhap", None, "4", "15", "False"),
    # filed in the wrong district on Wikidata, spelled differently from OSM
    ("Q12", "Bijaynagar Rural Municipality", "विजयनगर", None, "DS", "Syangja", None, "3", "10", "False"),
    # Nepali label only
    ("Q13", None, "रम्भा गाउँपालिका", None, "DR", "Ramechhap", None, "0", "5", "False"),
    # two items for one palika
    ("Q14", "Sotang Rural Municipality", None, None, "DR", "Ramechhap", None, "5", "30", "False"),
    ("Q15", "Sotang", None, None, "DR", "Ramechhap", None, "1", "8", "False"),
    ("Q16", "Old Sotang VDC", None, None, "DR", "Ramechhap", None, "2", "3", "True"),
], columns=WD_COLS)


@pytest.fixture(scope="module")
def result():
    lk = Linker(OSM, WD).run()
    links = lk.links().set_index("osm_relation")
    status = lk.wikidata_status().set_index("qid")
    return lk, links, status


def test_wrong_osm_tag_is_rejected_and_reported(result):
    lk, links, _ = result
    assert links.at["1", "qid"] == "Q11"
    assert links.at["2", "qid"] == "Q10"
    assert links.at["1", "osm_tag_status"] == "other_palika_item"
    assert {(c["qid"], c["osm_relation"]) for c in lk.conflicts} == {("Q10", "1")}


def test_wrong_district_item_found_by_national_fuzzy_pass(result):
    _, links, _ = result
    assert links.at["3", "qid"] == "Q12"
    assert links.at["3", "match_method"] == "fuzzy_other_district"
    assert links.at["3", "confidence"] == "needs_review"


def test_nepali_only_label_matches_through_romanisation(result):
    _, links, _ = result
    assert links.at["4", "qid"] == "Q13"


def test_duplicates_and_dissolved(result):
    _, links, status = result
    assert links.at["5", "qid"] == "Q14"  # more sitelinks -> primary
    assert status.at["Q15", "status"] == "duplicate"
    assert status.at["Q15", "duplicate_of"] == "Q14"
    assert status.at["Q16", "status"] == "dissolved"


def test_review_list_is_empty_when_everything_matched(result):
    lk, links, status = result
    assert lk.review(links.reset_index(), status.reset_index()).empty


@pytest.mark.parametrize(
    "a, b",
    [("चन्द्रकोट गाउँपालिका", "चन्द्रकोट गाउपालिका"), ("विजयनगर", "बिजयनगर"), ("शुद्धोधन", "सुद्धोधन")],
)
def test_nepali_key_variants(a, b):
    assert nepali_key(a) == nepali_key(b) != ""


def test_romanize():
    assert romanize("विजयनगर") == "wijayanagar"
    assert romanize("रम्भा") == "rambhaa"
    assert roman_key("नार्फु गाउँपालिका") == roman_key("Narphu") == "narpu"


def test_former_vdc_item_is_never_the_primary():
    osm = OSM[OSM["osm_relation"] == "4"]
    wd = pd.DataFrame([
        # the pre-2017 VDC item also typed as a rural municipality: more sitelinks, but not primary
        ("Q20", "Rambha", None, "Rambha Rural Municipality", "DR", "Ramechhap", None, "9", "12", "False", "True"),
        ("Q21", "Rambha Rural Municipality", None, None, "DR", "Ramechhap", None, "2", "4", "False", "False"),
    ], columns=[*WD_COLS, "is_vdc"])
    lk = Linker(osm, wd).run()
    assert lk.links().set_index("osm_relation").at["4", "qid"] == "Q21"
    assert lk.wikidata_status().set_index("qid").at["Q20", "duplicate_of"] == "Q21"
