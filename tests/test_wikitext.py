from src.transform.wikitext import (
    extract_infobox,
    parse_article,
    parse_fields,
    to_int,
    to_year,
    wards_from_text,
)

# Shaped like the real Chandrakot article (one field per line, links, comments, refs).
CHANDRAKOT = """{{Infobox settlement
<!--See the table at Infobox settlement for all fields-->
|name                   = Chandrakot (RM)
|native_name            = चन्द्रकोट गाउँपालिका
|type                   = [[Gaunpalika|Rural Municipality]]
|coordinates            = {{coord|28.12|83.45|display=inline,title}}
|subdivision_type       = Country
|subdivision_name       = {{flag|Nepal}}
|subdivision_type1      = [[Provinces of Nepal|Province]]
|subdivision_name1      = [[Lumbini Province|Lumbini]]
|subdivision_type2      = [[Districts of Nepal|District]]
|subdivision_name2      = [[Gulmi District|Gulmi]]
|subdivision_type3      = Wards
|subdivision_name3      = 8
|population_as_of       = [[2021 Nepal census|2021]]<ref>{{cite web|url=x}}</ref>
|population_total       = 22,151
}}
'''Chandrakot''' is a rural municipality in [[Gulmi District]]."""

# Several fields on one line, district via the lead sentence, wards only in the text.
SAME_LINE = """{{Infobox settlement | name = Bijaynagar | type = Rural Municipality | population_total = {{formatnum:31024}} | population_as_of = 2011 }}
'''Bijaynagar Rural Municipality''' is a [[Gaunpalika]] in [[Kapilvastu District]] in
[[Lumbini Province]]. The rural municipality is divided into seven wards."""


def test_extract_infobox_handles_nested_templates():
    box = extract_infobox(CHANDRAKOT)
    assert box.startswith("Infobox settlement")
    assert "{{coord|28.12|83.45|display=inline,title}}" in box
    assert extract_infobox("no infobox here") is None


def test_parse_fields_ignores_pipes_inside_links_and_templates():
    fields = parse_fields(extract_infobox(CHANDRAKOT))
    assert fields["subdivision_name2"] == "[[Gulmi District|Gulmi]]"
    assert fields["coordinates"].startswith("{{coord|28.12")
    assert "<ref" not in fields["population_as_of"]


def test_parse_article_infobox_fields():
    a = parse_article(CHANDRAKOT)
    assert a["district_link"] == "Gulmi District"
    assert a["district_from"] == "infobox"
    assert a["province_text"] == "Lumbini"
    assert (a["wards"], a["wards_from"]) == (8, "infobox")
    assert (a["population"], a["population_year"]) == (22151, 2021)
    assert a["type"] == "rural_municipality"
    assert a["native_name"] == "चन्द्रकोट गाउँपालिका"


def test_parse_article_fallbacks_for_same_line_infobox():
    a = parse_article(SAME_LINE)
    assert a["district_link"] == "Kapilvastu District"
    assert a["district_from"] == "lead"
    assert (a["wards"], a["wards_from"]) == (7, "text")
    assert (a["population"], a["population_year"]) == (31024, 2011)


def test_number_helpers():
    assert to_int("22,151") == 22151
    assert to_int("[[Ward|nine]]") == 9
    assert to_int("") is None
    assert to_year("[[2011 Nepal census|2011]]") == 2011
    assert to_year("unknown") is None
    assert wards_from_text("It has 12 wards.") == 12
    assert wards_from_text("Each ward in the VDC is connected") is None
