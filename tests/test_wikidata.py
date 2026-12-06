import pandas as pd

from src.common import config as C
from src.ingest.wikidata import build_palika_table, class_selector, flatten_bindings


def test_flatten_bindings_strips_entity_prefix():
    result = {
        "results": {
            "bindings": [
                {
                    "item": {"type": "uri", "value": "http://www.wikidata.org/entity/Q123"},
                    "labelEn": {"type": "literal", "value": "Sotang Rural Municipality"},
                }
            ]
        }
    }
    assert flatten_bindings(result) == [{"item": "Q123", "labelEn": "Sotang Rural Municipality"}]


def test_class_selector_lists_all_classes():
    sel = class_selector([C.CLASS_RURAL_MUNICIPALITY, C.CLASS_MUNICIPALITY])
    assert f"wd:{C.CLASS_RURAL_MUNICIPALITY}" in sel and f"wd:{C.CLASS_MUNICIPALITY}" in sel


def _core(item, cls, **extra):
    return {"item": item, "cls": cls, "labelEn": f"name {item}", **extra}


def test_build_palika_table_merges_rows_and_picks_latest_population():
    core = [
        _core("Q1", C.CLASS_RURAL_MUNICIPALITY, enwiki="A"),
        _core("Q1", C.CLASS_MUNICIPALITY, enwiki="A"),  # same item typed twice
        _core("Q2", C.CLASS_MUNICIPALITY, dissolved="2017-03-10T00:00:00Z"),
    ]
    parents = [
        {"item": "Q1", "parent": "QD", "parentCls": C.CLASS_DISTRICT, "parentLabel": "Solukhumbu District"},
        {"item": "Q1", "parent": "QP", "parentCls": C.CLASS_PROVINCE, "parentLabel": "Koshi Province"},
    ]
    pops = [
        {"item": "Q1", "pop": "9000", "popDate": "2011-06-22T00:00:00Z"},
        {"item": "Q1", "pop": "8500", "popDate": "2021-11-25T00:00:00Z"},
    ]
    df = build_palika_table(core, parents, pops).set_index("qid")

    assert df.loc["Q1", "types"] == "municipality|rural_municipality"
    assert df.loc["Q1", "district_labels"] == "Solukhumbu District"
    assert df.loc["Q1", "province_qids"] == "QP"
    assert df.loc["Q1", "population_latest"] == "8500"
    assert df.loc["Q1", "population_date"] == "2021-11-25"
    assert df.loc["Q1", "n_population_values"] == 2
    assert not df.loc["Q1", "looks_dissolved"]
    assert df.loc["Q2", "looks_dissolved"]
    assert pd.isna(df.loc["Q2", "population_latest"])
