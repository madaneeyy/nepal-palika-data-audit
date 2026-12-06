"""Parse the raw downloads into normalised tables in data/interim/.
parse_osm writes the district reference that the other parsers resolve against, so it runs first.

Usage:  python run_day2.py   (after run_day1.py)
"""

from src.transform import parse_hdx, parse_nso, parse_osm, parse_wikidata, parse_wikipedia

STEPS = (parse_osm, parse_hdx, parse_nso, parse_wikidata, parse_wikipedia)

if __name__ == "__main__":
    for step in STEPS:
        print(f"\n=== {step.__name__} ===")
        step.main()
