"""Resolve any district reference (Wikidata QID, Wikipedia link, plain name) to one of the
77 canonical districts. Canonical = the Wikidata QIDs tagged on OSM district boundaries
(all 77 carry one; see data/interim/districts_reference.csv)."""

import re

import pandas as pd

from src.common import config as C
from src.transform.text import name_key

# Explicit aliases for districts renamed or split in 2017, and spellings the generic
# normalisation can't reconcile. Keys use alias_key(); values are canonical district names
# as they appear in districts_reference.csv (from OSM name:en).
ALIASES = {
    "tanahu": "Tanahun",
    "makawanpur": "Makwanpur",
    "terhathum": "Tehrathum",
    "chitawan": "Chitwan",
    "parasi": "Nawalparasi W",
    "nawalparasiwest": "Nawalparasi W",
    "nawalparasiw": "Nawalparasi W",
    "nawalparasiwestofbardaghatsusta": "Nawalparasi W",
    "nawalparasibardaghatsustawest": "Nawalparasi W",
    "nawalpur": "Nawalpur District",
    "nawalparasieast": "Nawalpur District",
    "nawalparasieastofbardaghatsusta": "Nawalpur District",
    "nawalparasibardaghatsustaeast": "Nawalpur District",
    "westrukum": "Western Rukum District",
    "westernrukum": "Western Rukum District",
    "rukumwest": "Western Rukum District",
    "rukumpaschim": "Western Rukum District",
    "eastrukum": "Eastern Rukum",
    "easternrukum": "Eastern Rukum",
    "rukumeast": "Eastern Rukum",
    "rukumpurba": "Eastern Rukum",
}


def alias_key(text: str) -> str:
    """Lower-case letters only, without the word 'district'; keeps bracket contents."""
    return re.sub(r"[^a-z]", "", text.lower().replace("district", ""))


class DistrictResolver:
    def __init__(self, reference: pd.DataFrame, wikidata_districts: pd.DataFrame):
        self.ref = reference.set_index("district_qid")
        self.canonical = set(self.ref.index)
        self.province_of = self.ref["province_qid"].to_dict()
        self.province_name_of = self.ref["province_name"].to_dict()
        self.name_of = self.ref["district_name"].to_dict()

        self.by_title: dict[str, str] = {}
        keys: dict[str, set[str]] = {}

        def add_key(text, qid):
            k = name_key(text)
            if k:
                keys.setdefault(k, set()).add(qid)

        qid_by_name = {row["district_name"]: qid for qid, row in self.ref.iterrows()}
        self.by_alias = {k: qid_by_name[v] for k, v in ALIASES.items() if v in qid_by_name}
        self.label_of: dict[str, str] = {}
        for qid, row in self.ref.iterrows():
            add_key(row["district_name"], qid)
        for _, row in wikidata_districts.iterrows():
            qid = row["qid"]
            if isinstance(row.get("label_en"), str):
                self.label_of[qid] = row["label_en"]
            if isinstance(row.get("enwiki_title"), str):
                self.by_title[row["enwiki_title"].lower()] = qid
                add_key(row["enwiki_title"], qid)
            add_key(row.get("label_en"), qid)
        # Keep only keys that point to exactly one district; ambiguous ones (e.g. "rukum")
        # are left unresolved on purpose and reported.
        self.by_key = {k: next(iter(v)) for k, v in keys.items() if len(v) == 1}
        self.ambiguous_keys = {k for k, v in keys.items() if len(v) > 1}

    @classmethod
    def load(cls) -> "DistrictResolver":
        return cls(
            pd.read_csv(C.INTERIM / "districts_reference.csv", encoding="utf-8", dtype=str),
            pd.read_csv(C.RAW_WIKIDATA / "districts_wikidata.csv", encoding="utf-8", dtype=str),
        )

    def resolve(self, text: str | None) -> tuple[str | None, str]:
        """Return (qid, how). qid may be a non-canonical Wikidata district (e.g. pre-2017
        'Rukum District'); check `is_canonical` before trusting it."""
        if not isinstance(text, str) or not text.strip():
            return None, "empty"
        t = text.strip()
        if t in self.canonical:
            return t, "qid"
        if re.fullmatch(r"Q\d+", t):  # non-canonical Wikidata district item: try its label
            label = self.label_of.get(t)
            qid, how = self.resolve(label) if label else (None, "unresolved")
            return (qid, f"qid->{how}") if self.is_canonical(qid) else (t, "qid-noncanonical")
        if alias_key(t) in self.by_alias:
            return self.by_alias[alias_key(t)], "alias"
        if t.lower() in self.by_title:
            return self.by_title[t.lower()], "title"
        k = name_key(t)
        if k in self.by_key:
            return self.by_key[k], "name"
        if k in self.ambiguous_keys:
            return None, "ambiguous"
        return None, "unresolved"

    def is_canonical(self, qid: str | None) -> bool:
        return qid in self.canonical
