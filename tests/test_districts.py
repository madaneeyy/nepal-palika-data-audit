import pandas as pd
import pytest

from src.transform.districts import DistrictResolver

REFERENCE = pd.DataFrame(
    [
        ("Q1", "Kavrepalanchok", "QP3", "Bagamati Province"),
        ("Q2", "Tanahun", "QP4", "Gandaki Province"),
        ("Q3", "Nawalparasi W", "QP5", "Lumbini Province"),
        ("Q8", "Nawalpur District", "QP4", "Gandaki Province"),
        ("Q4", "Western Rukum District", "QP6", "Karnali Province"),
        ("Q5", "Eastern Rukum", "QP5", "Lumbini Province"),
        ("Q6", "Makwanpur", "QP3", "Bagamati Province"),
        ("Q7", "Tehrathum", "QP1", "Koshi Province"),
    ],
    columns=["district_qid", "district_name", "province_qid", "province_name"],
)
WIKIDATA = pd.DataFrame(
    [
        ("Q1", "Kavrepalanchok District", "Kavrepalanchok District"),
        ("Q2", "Tanahun District", "Tanahun District"),
        ("Q90", "Parasi District", "Parasi District"),  # duplicate item for Nawalparasi W
        ("Q91", "Rukum District", "Rukum District"),  # pre-2017, split into East and West
    ],
    columns=["qid", "label_en", "enwiki_title"],
)


@pytest.fixture
def res():
    return DistrictResolver(REFERENCE, WIKIDATA)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Q1", "Q1"),
        ("Kavrepalanchok District", "Q1"),  # exact Wikipedia title
        ("Kavrepalanchowk District", "Q1"),  # spelling variant
        ("Kabhrepalanchok", "Q1"),
        ("Tanahu District", "Q2"),  # alias
        ("Parasi District", "Q3"),  # alias beats the duplicate item's title
        ("Q90", "Q3"),  # duplicate Wikidata item resolved through its label
        ("West Rukum District", "Q4"),
        ("Rukum East", "Q5"),
        ("Makawanpur District", "Q6"),
        ("Terhathum", "Q7"),
    ],
)
def test_resolve_to_canonical(res, text, expected):
    qid, _ = res.resolve(text)
    assert qid == expected
    assert res.is_canonical(qid)


def test_old_rukum_stays_noncanonical(res):
    qid, how = res.resolve("Q91")
    assert qid == "Q91" and how == "qid-noncanonical"
    assert not res.is_canonical(qid)


def test_empty_and_unknown(res):
    assert res.resolve(None) == (None, "empty")
    assert res.resolve("Chhedagad 5")[0] is None


def test_province_lookup(res):
    assert res.province_name_of["Q4"] == "Karnali Province"
