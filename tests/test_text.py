import math

import pytest

from src.transform.text import name_key, type_from_english, type_from_nepali


@pytest.mark.parametrize(
    "name, expected",
    [
        ("काठमाडौं महानगरपालिका", "metropolitan_city"),
        ("हेटौँडा उपमहानगरपालिका", "sub_metropolitan_city"),  # must not be read as metropolitan
        ("चन्द्रकोट गाउँपालिका", "rural_municipality"),
        ("चन्द्रकोट गाउपालिका", "rural_municipality"),  # spelling without chandrabindu
        ("इटहरी उपमहानगरपालिका", "sub_metropolitan_city"),
        ("बिरेन्द्रनगर नगरपालिका", "municipality"),
        ("Tokha", None),
        (None, None),
        (math.nan, None),
    ],
)
def test_type_from_nepali(name, expected):
    assert type_from_nepali(name) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Rural Municipality", "rural_municipality"),
        ("Gaunpalika", "rural_municipality"),
        ("Sub-Metropolitan City", "sub_metropolitan_city"),
        ("Metropolitan City", "metropolitan_city"),
        ("Municipality", "municipality"),
        ("Village development committee", None),
    ],
)
def test_type_from_english(text, expected):
    assert type_from_english(text) == expected


@pytest.mark.parametrize(
    "a, b",
    [
        ("Sotang Rural Municipality", "Sotang Gaunpalika"),
        ("Chandrakot (RM)", "Chandrakot Rural Municipality"),
        ("Bhagwanpur, Siraha", "Bhagwanpur"),
        ("Kavrepalanchowk District", "Kabhrepalanchok"),
        ("Sindhupalchowk", "Sindhupalchok District"),
        ("Rajpur Farhadawa", "Rajpur Pharhadawa"),
    ],
)
def test_name_key_equates_spelling_variants(a, b):
    assert name_key(a) == name_key(b)


def test_name_key_keeps_different_places_apart():
    assert name_key("Itahari") != name_key("Inaruwa")
    assert name_key(math.nan) == ""


def test_nso_metropolitian_spelling():
    assert type_from_english("Pokhara Metropolitian City") == "metropolitan_city"
    assert type_from_english("Dharan Sub-Metropolitian City") == "sub_metropolitan_city"
    assert name_key("Dharan Sub-Metropolitian City") == name_key("Dharan")
