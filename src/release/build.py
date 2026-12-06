"""Day 6 - build the dataset release in release/.

  release/palikas.csv       one row per official local level (753), linked across all sources
  release/findings.csv      every finding of the audit (high confidence and needs_review)
  release/datapackage.json  Frictionless Data Package: per-column description, source and licence
  release/README.md         data card: what it is, licence, attribution, known limits

Licence: the release contains data derived from OpenStreetMap (boundary IDs, areas, centroids,
ward counts, Nepali names), so as a whole it is a derivative database under ODbL 1.0. Other
inputs are compatible and are credited per column: Wikidata (CC0), Survey Department via HDX
(CC BY-IGO), NSO census 2021 (no licence stated; attribution), English Wikipedia (CC BY-SA 4.0;
only titles and single facts are reused).

Run:  python -m src.release.build
"""

import hashlib
import json
import shutil
from datetime import UTC, datetime

import pandas as pd

from src.common import config as C

RELEASE = C.ROOT / "release"

SOURCES = {
    "osm": {"title": "OpenStreetMap contributors", "path": "https://www.openstreetmap.org/copyright",
            "license": "ODbL-1.0"},
    "wikidata": {"title": "Wikidata", "path": "https://www.wikidata.org", "license": "CC0-1.0"},
    "hdx": {"title": "Survey Department of Nepal, Nepal COD-AB via OCHA HDX",
            "path": "https://data.humdata.org/dataset/cod-ab-npl", "license": "CC-BY-IGO-3.0"},
    "nso": {"title": "National Statistics Office of Nepal, National Population and Housing Census 2021",
            "path": "https://censusresults.nsonepal.gov.np/", "license": "none stated; attribution given"},
    "wikipedia": {"title": "English Wikipedia contributors", "path": "https://en.wikipedia.org",
                  "license": "CC-BY-SA-4.0"},
    "audit": {"title": "This audit (derived)", "path": "", "license": "ODbL-1.0"},
}

# column -> (type, description, source key)
PALIKA_FIELDS = {
    "pcode": ("string", "Official local-level code (P-code), e.g. NP0101301", "hdx"),
    "osm_relation": ("integer", "OpenStreetMap boundary relation ID (empty for the 4 local levels with no OSM boundary)", "osm"),
    "wikidata_qid": ("string", "Linked Wikidata item", "wikidata"),
    "enwiki_title": ("string", "English Wikipedia article title (empty if the sitelink redirects elsewhere)", "wikipedia"),
    "name_official": ("string", "Official name in the Survey Department register", "hdx"),
    "name_ne": ("string", "Nepali name (OSM name:ne, else the Wikidata Nepali label)", "osm"),
    "type": ("string", "Official type: rural_municipality, municipality, sub_metropolitan_city, metropolitan_city", "hdx"),
    "district_qid": ("string", "Wikidata item of the official district", "wikidata"),
    "district": ("string", "District name", "hdx"),
    "province_qid": ("string", "Wikidata item of the province", "wikidata"),
    "province": ("string", "Province, derived spatially from OSM boundaries", "osm"),
    "wards_official": ("integer", "Number of wards, NSO census 2021", "nso"),
    "households": ("integer", "Households, NSO census 2021", "nso"),
    "wards_osm": ("integer", "Ward boundaries found in OSM", "osm"),
    "area_km2": ("number", "Area of the OSM boundary, km2 (UTM 45N)", "osm"),
    "lat": ("number", "Centroid latitude of the OSM boundary", "osm"),
    "lon": ("number", "Centroid longitude of the OSM boundary", "osm"),
    "population": ("integer", "Population (NSO census 2021 for all 753)", "nso"),
    "population_year": ("integer", "Year of the population figure", "nso"),
    "population_source": ("string", "Source of the population figure", "nso"),
    "link_method": ("string", "How the Wikidata item was linked (osm_wikidata_tag, name_same_district, ...)", "audit"),
    "link_confidence": ("string", "high, or needs_review for fuzzy / cross-district links", "audit"),
    "errors_high": ("integer", "High-confidence errors found for this local level", "audit"),
    "stale_high": ("integer", "High-confidence out-of-date values", "audit"),
    "gaps_high": ("integer", "High-confidence gaps (missing values or references)", "audit"),
}
FINDING_FIELDS = {
    "finding_id": ("string", "Finding identifier (stable within one audit run only)", "audit"),
    "check": ("string", "Rule that produced the finding (see src/checks/rules.py)", "audit"),
    "source": ("string", "Source the finding is about: wikidata, osm or wikipedia", "audit"),
    "field": ("string", "Field checked (district, population, type, name, wards, ...)", "audit"),
    "severity": ("string", "error | stale | gap | variant", "audit"),
    "cause": ("string", "wrong | outdated | naming | missing | duplicate | unclear", "audit"),
    "confidence": ("string", "high | needs_review; headline numbers use high only", "audit"),
    "pcode": ("string", "Official local-level code", "hdx"),
    "osm_relation": ("integer", "OSM boundary relation ID", "osm"),
    "qid": ("string", "Wikidata item concerned", "wikidata"),
    "palika": ("string", "Local-level name", "audit"),
    "district_qid": ("string", "District item", "wikidata"),
    "district_name": ("string", "District name", "audit"),
    "province_name": ("string", "Province name", "audit"),
    "palika_type": ("string", "Type of local level", "audit"),
    "value": ("string", "Value found in the source", "audit"),
    "expected": ("string", "Value expected from the official reference, where there is one", "audit"),
    "note": ("string", "Explanation", "audit"),
}


def sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resource(name: str, fields: dict, df: pd.DataFrame) -> dict:
    missing = set(df.columns) ^ set(fields)
    if missing:
        raise ValueError(f"{name}: columns and field descriptions differ: {sorted(missing)}")
    path = RELEASE / f"{name}.csv"
    return {
        "name": name, "path": f"{name}.csv", "format": "csv", "mediatype": "text/csv", "encoding": "utf-8",
        "bytes": path.stat().st_size, "hash": f"sha256:{sha256(path)}",
        "schema": {"fields": [{"name": c, "type": t, "description": d, "source": SOURCES[s]["title"],
                               "license": SOURCES[s]["license"]} for c, (t, d, s) in fields.items()],
                   "primaryKey": "pcode" if name == "palikas" else "finding_id"},
    }


def data_card(palikas: pd.DataFrame, findings: pd.DataFrame, version: str) -> str:
    high = findings[findings["confidence"] == "high"]
    return f"""# Nepal local levels: linked open data and quality findings

Version {version}. One row per official local level (palika) of Nepal ({len(palikas)}), linked across
OpenStreetMap, Wikidata and English Wikipedia, with the official register (Survey Department) and
the 2021 census (National Statistics Office); plus {len(findings):,} data-quality findings
({len(high):,} high confidence) from the audit in this repository.

## Files
- `palikas.csv`: P-code, OSM relation, Wikidata item, Wikipedia title, official name and type,
  district, province, census population, households and wards, and counts of findings.
- `findings.csv`: one row per finding (rule, source, severity, cause, confidence, value found,
  value expected).
- `datapackage.json`: column descriptions, with the source and licence of every column.

## Licence
This dataset is made available under the
[Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/), because it
contains data derived from OpenStreetMap. If you publish a database derived from it, share it under
ODbL too; if you publish a produced work (a chart, a paper), attribute as below.

## Attribution
Please credit:
- © OpenStreetMap contributors (ODbL 1.0)
- Wikidata (CC0)
- Survey Department of Nepal, Nepal administrative boundaries (COD-AB), via OCHA HDX (CC BY-IGO 3.0)
- National Statistics Office of Nepal, National Population and Housing Census 2021
  (the results portal states no licence; figures are republished as aggregates, with attribution)
- English Wikipedia contributors (CC BY-SA 4.0; only article titles and single facts are reused)

## Known limits
- Findings marked `needs_review` depend on a fuzzy or cross-district match; they are not
  verified and are left out of headline numbers.
- A name that differs from the official register may be a recent official rename not yet in the
  register.
- Wikipedia and Wikidata change daily; findings describe the sources on the download date.
"""


def main() -> None:
    RELEASE.mkdir(exist_ok=True)
    palikas = pd.read_csv(C.CLEAN / "palikas.csv", dtype=str)
    findings = pd.read_csv(C.CLEAN / "findings.csv", dtype=str)
    shutil.copyfile(C.CLEAN / "palikas.csv", RELEASE / "palikas.csv")
    shutil.copyfile(C.CLEAN / "findings.csv", RELEASE / "findings.csv")
    version = datetime.now(UTC).strftime("%Y.%m.%d")
    package = {
        "name": "nepal-local-levels-open-data-audit",
        "title": "Nepal's 753 local levels: linked open data and data-quality findings",
        "version": version,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "licenses": [{"name": "ODbL-1.0", "path": "https://opendatacommons.org/licenses/odbl/1-0/",
                      "title": "Open Data Commons Open Database License 1.0"}],
        "sources": [{"title": s["title"], "path": s["path"], "license": s["license"]}
                    for k, s in SOURCES.items() if k != "audit"],
        "resources": [resource("palikas", PALIKA_FIELDS, palikas), resource("findings", FINDING_FIELDS, findings)],
    }
    (RELEASE / "datapackage.json").write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8")
    (RELEASE / "README.md").write_text(data_card(palikas, findings, version), encoding="utf-8")
    print(f"wrote {RELEASE}: palikas {len(palikas)}, findings {len(findings)}, version {version}")


if __name__ == "__main__":
    main()
