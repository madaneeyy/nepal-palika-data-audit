from src.ingest.osm import to_geojson, units_table

# A tiny square relation in Overpass "out geom" format.
SQUARE = [
    {"lat": 27.0, "lon": 85.0},
    {"lat": 27.0, "lon": 85.1},
    {"lat": 27.1, "lon": 85.1},
    {"lat": 27.1, "lon": 85.0},
    {"lat": 27.0, "lon": 85.0},
]
RAW = {
    "elements": [
        {
            "type": "relation",
            "id": 111,
            "tags": {
                "type": "boundary",
                "boundary": "administrative",
                "admin_level": "7",
                "name": "टेस्ट गाउँपालिका",
                "name:en": "Test Rural Municipality",
                "wikidata": "Q1",
            },
            "members": [{"type": "way", "ref": 1, "role": "outer", "geometry": SQUARE}],
        },
        {
            "type": "relation",
            "id": 222,
            "tags": {"admin_level": "6", "name": "Some District"},
            "members": [],
        },
    ]
}


def test_units_table_filters_by_level_and_renames_tags():
    t = units_table(RAW["elements"], "7")
    assert list(t["osm_relation"]) == ["111"]
    assert t.loc[0, "name_en"] == "Test Rural Municipality"
    assert t.loc[0, "wikidata"] == "Q1"


def test_to_geojson_builds_polygon():
    fc = to_geojson(RAW)
    polys = [f for f in fc["features"] if f["properties"].get("id") == 111]
    assert len(polys) == 1
    assert polys[0]["geometry"]["type"] in ("Polygon", "MultiPolygon")
