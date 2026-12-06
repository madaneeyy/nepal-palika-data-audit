"""Paths, endpoints and Wikidata identifiers shared by all pipeline steps."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
RAW_WIKIDATA = RAW / "wikidata"
RAW_OSM = RAW / "osm"
RAW_WIKIPEDIA = RAW / "wikipedia"
RAW_HDX = RAW / "hdx"  # official register (Survey Department via UN OCHA / HDX)
RAW_NSO = RAW / "nso"  # official 2021 census (National Statistics Office)
INTERIM = DATA / "interim"  # parsed per-source tables (Day 2), re-creatable
CLEAN = DATA / "clean"
RESULTS = DATA / "results"

# Wikimedia asks automated clients for a descriptive User-Agent.
USER_AGENT = "nepal-palika-data-audit/0.1 (student research project; python-requests)"

WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
OVERPASS_API = "https://overpass-api.de/api/interpreter"

# Wikidata classes (verified 6 Dec 2026 with SPARQL).
CLASS_RURAL_MUNICIPALITY = "Q29467088"  # rural municipality of Nepal (gaunpalika)
CLASS_MUNICIPALITY = "Q3492039"  # municipality of Nepal (nagarpalika)
CLASS_SUB_METROPOLITAN = "Q28544871"  # sub-metropolitan municipality of Nepal
CLASS_DISTRICT = "Q2537537"  # district of Nepal
CLASS_VDC = "Q1530705"  # village development committee (pre-2017 local unit)
CLASS_PROVINCE = "Q22049119"  # province of Nepal

PALIKA_CLASSES = {
    CLASS_RURAL_MUNICIPALITY: "rural_municipality",
    CLASS_MUNICIPALITY: "municipality",
    CLASS_SUB_METROPOLITAN: "sub_metropolitan_city",
}

# The six metropolitan cities have no consistent Wikidata class (e.g. Kathmandu is
# typed "city" / "municipality"), so they are seeded by English Wikipedia title and
# resolved to QIDs at run time.
METROPOLITAN_ENWIKI_TITLES = [
    "Kathmandu",
    "Pokhara",
    "Lalitpur, Nepal",
    "Bharatpur, Nepal",
    "Biratnagar",
    "Birgunj",
]

# Reference counts from the 2017 federal restructuring, used for sanity checks.
EXPECTED = {
    "provinces": 7,
    "districts": 77,
    "local_levels": 753,
    "rural_municipality": 460,
    "municipality": 276,
    "sub_metropolitan_city": 11,
    "metropolitan_city": 6,
    "wards": 6743,
}

# OSM district boundaries whose wikidata= tag points to the wrong item. The canonical district
# key is otherwise the OSM tag; these are corrected here and reported as findings.
# Q28588 = undivided "Nawalparasi District" (split in 2017); the western boundary is Q50824791.
OSM_DISTRICT_QID_FIXES = {"Q28588": "Q50824791"}

# OSM admin_level values for Nepal (checked with Overpass on 6 Dec 2026).
OSM_LEVELS = {"province": "4", "district": "6", "local_level": "7", "ward": "9"}
