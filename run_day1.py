"""Download every source: Wikidata (+ statement references) -> OSM -> Wikipedia -> HDX register.

Usage:  python run_day1.py
"""

from src.ingest import hdx, nso, osm, summary, wikidata, wikidata_refs, wikipedia

STEPS = (wikidata, wikidata_refs, osm, wikipedia, hdx, nso, summary)

if __name__ == "__main__":
    for step in STEPS:
        print(f"\n=== {step.__name__} ===")
        step.main()
