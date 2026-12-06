"""Day 4 - download how each palika's key Wikidata statements are referenced (traceability).

For every palika item, for its "located in" (P131), "population" (P1082) and "instance of"
(P31) statements: which reference properties back each statement.

Each statement is classed as
  sourced   a real source: "stated in" (P248), "reference URL" (P854), or anything else
  imported  only "imported from Wikimedia project" (P143) / Wikimedia import URL (P4656),
            optionally with "retrieved" (P813) - i.e. copied from Wikipedia, not sourced
  none      no reference at all

Outputs (data/raw/wikidata/):
  raw_references.json          raw SPARQL rows
  statement_references.csv     one row per statement: qid, property, value, ref_class, ref_props

Run:  python -m src.ingest.wikidata_refs
"""

import pandas as pd

from src.common import config as C
from src.common.http import PoliteSession
from src.common.io import write_json
from src.ingest.wikidata import ENTITY_PREFIX

PROPERTIES = ("P131", "P1082", "P31")
IMPORT_ONLY = {"P143", "P4656", "P813"}  # imported from / import URL / retrieved
REF_PREFIX = "http://www.wikidata.org/prop/reference/"
STATEMENT_PREFIX = "http://www.wikidata.org/entity/statement/"
BATCH = 200


def references_query(qids: list[str]) -> str:
    items = " ".join(f"wd:{q}" for q in qids)
    props = " ".join(f"(p:{p} ps:{p} \"{p}\")" for p in PROPERTIES)
    return f"""
SELECT ?item ?prop ?st ?value ?ref ?refProp WHERE {{
  VALUES ?item {{ {items} }}
  VALUES (?p ?ps ?prop) {{ {props} }}
  ?item ?p ?st . ?st ?ps ?value .
  OPTIONAL {{
    ?st prov:wasDerivedFrom ?ref . ?ref ?refProp ?refValue .
    FILTER(STRSTARTS(STR(?refProp), "{REF_PREFIX}"))
  }}
}}"""


def ref_class(ref_props: set[str]) -> str:
    if not ref_props:
        return "none"
    return "imported" if ref_props <= IMPORT_ONLY else "sourced"


def statements_table(rows: list[dict]) -> pd.DataFrame:
    """Collapse SPARQL rows (one per reference property) to one row per statement."""
    by_statement: dict[str, dict] = {}
    for r in rows:
        st = r["st"].removeprefix(STATEMENT_PREFIX)
        rec = by_statement.setdefault(
            st, {"qid": r["item"], "property": r["prop"], "value": r["value"], "props": set()}
        )
        if r.get("refProp"):
            rec["props"].add(r["refProp"].removeprefix(REF_PREFIX).split("/")[0])
    out = [
        {"qid": v["qid"], "property": v["property"], "value": v["value"].removeprefix(ENTITY_PREFIX),
         "statement": st, "ref_class": ref_class(v["props"]), "ref_props": "|".join(sorted(v["props"]))}
        for st, v in by_statement.items()
    ]
    return pd.DataFrame(out, columns=["qid", "property", "value", "statement", "ref_class", "ref_props"])


def post_sparql(session: PoliteSession, query: str) -> list[dict]:
    resp = session.post(
        C.WIKIDATA_SPARQL, data={"query": query}, headers={"Accept": "application/sparql-results+json"}
    )
    return [{k: v["value"].removeprefix(ENTITY_PREFIX) for k, v in b.items()}
            for b in resp.json()["results"]["bindings"]]


def main() -> None:
    qids = pd.read_csv(C.RAW_WIKIDATA / "palikas_wikidata.csv", dtype=str)["qid"].tolist()
    session = PoliteSession(min_interval=1.0)
    rows: list[dict] = []
    for i in range(0, len(qids), BATCH):
        rows += post_sparql(session, references_query(qids[i : i + BATCH]))
        print(f"  references: {min(i + BATCH, len(qids))}/{len(qids)} items, {len(rows)} rows")
    write_json(C.RAW_WIKIDATA / "raw_references.json", rows)
    table = statements_table(rows)
    table.to_csv(C.RAW_WIKIDATA / "statement_references.csv", index=False, encoding="utf-8")
    print(table.groupby(["property", "ref_class"]).size().unstack(fill_value=0))


if __name__ == "__main__":
    main()
