"""Day 3 - link each OSM local-level boundary to its Wikidata item (and so its Wikipedia article).

Wikipedia rows are already keyed by Wikidata QID (articles were fetched through sitelinks), so
the matching problem is OSM boundary <-> Wikidata item. OSM is the reference: its boundaries
are spatially consistent and their district is derived geometrically, not copied from text.

Passes, strongest evidence first. Each pass only links what earlier passes left open.
  1. osm_wikidata_tag     OSM boundary carries wikidata=Q...
  2. wikidata_osm_link    Wikidata item carries "OSM relation ID" (P402)
  3. osm_wikipedia_tag    OSM wikipedia=en:Title equals the item's English Wikipedia sitelink
  4. name_same_district   Latin or Devanagari name key equal, same canonical district
  5. fuzzy_same_district  mutual best similarity >= FUZZY_SAME within the same district
                          (spelling variants, prefixes such as Ramdhuni / Ramdhuni-Bhasi, and
                          Nepali-only labels compared through a rough romanisation)
  6. name_other_district  name key unique among all boundaries, but Wikidata puts the item in
                          another district or none (this is how wrong-district items are found)
  7. fuzzy_other_district mutual best similarity >= FUZZY_NATIONAL among everything still open

A Wikidata item that matches an already-linked boundary becomes a duplicate candidate of the
item linked first. Nothing is merged or dropped here; Day 4 turns these into findings.

Outputs (data/interim/):
  palika_links.csv       one row per OSM boundary, with its primary QID and how it was matched
  wikidata_status.csv    one row per Wikidata item: matched / duplicate / dissolved / unmatched
  match_conflicts.csv    strong keys that contradict each other
  match_review.csv       districts where boundaries and items are both left over (renames?)
  DAY3_SUMMARY.md

Run:  python -m src.match.link
"""

import re
from difflib import SequenceMatcher

import pandas as pd

from src.common import config as C
from src.transform.text import name_key, nepali_key, roman_key

FUZZY_SAME = 0.8
FUZZY_NATIONAL = 0.88
STRONG = ("osm_wikidata_tag", "wikidata_osm_link", "osm_wikipedia_tag")
REVIEW = ("fuzzy_same_district", "name_other_district", "fuzzy_other_district")

DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def _s(v) -> str:
    return v if isinstance(v, str) else ""


def _title(v) -> str:
    """'en:Resunga_Municipality' / 'Resunga Municipality' -> 'resunga municipality'."""
    t = _s(v)
    if t[:3].lower() == "en:":
        t = t[3:]
    elif re.match(r"^[a-z-]{2,10}:", t):  # another language's Wikipedia
        return ""
    return t.replace("_", " ").strip().lower()


def prepare_osm(osm: pd.DataFrame) -> pd.DataFrame:
    o = osm.copy()
    o["osm_relation"] = o["osm_relation"].astype(str)

    def lat_keys(r):
        names = [r.get("name_en"), r.get("name") if not DEVANAGARI.search(_s(r.get("name"))) else None]
        names += [_title(r.get("wikipedia")), r.get("official_name")]
        return {k for k in map(name_key, names) if k}

    def ne_keys(r):
        names = [r.get("name_ne"), r.get("name") if DEVANAGARI.search(_s(r.get("name"))) else None]
        return {k for k in map(nepali_key, names) if k}

    o["lat_keys"] = o.apply(lat_keys, axis=1)
    o["ne_keys"] = o.apply(ne_keys, axis=1)
    o["rom_keys"] = o.apply(
        lambda r: {k for k in (roman_key(r.get("name_ne")), roman_key(r.get("name"))) if k}, axis=1
    )
    return o


def prepare_wikidata(wd: pd.DataFrame) -> pd.DataFrame:
    w = wd.copy()
    w["lat_keys"] = w.apply(
        lambda r: {k for k in (name_key(r.get("label_en")), name_key(r.get("enwiki_title"))) if k}, axis=1
    )
    w["ne_keys"] = w["label_ne"].map(lambda v: {nepali_key(v)} - {""})
    w["rom_keys"] = w["label_ne"].map(lambda v: {roman_key(v)} - {""})
    for col in ("n_sitelinks", "n_statements"):
        w[col] = pd.to_numeric(w.get(col), errors="coerce").fillna(0).astype(int)
    w["qnum"] = w["qid"].str[1:].astype(int)
    return w


class Linker:
    def __init__(self, osm: pd.DataFrame, wd: pd.DataFrame):
        self.osm = prepare_osm(osm).set_index("osm_relation", drop=False)
        dissolved = wd.get("looks_dissolved", pd.Series(False, index=wd.index)).astype(str) == "True"
        self.dissolved = wd[dissolved]
        self.wd = prepare_wikidata(wd[~dissolved]).set_index("qid", drop=False)

        self.qid_of: dict[str, str] = {}  # osm_relation -> primary qid
        self.osm_of: dict[str, str] = {}  # qid -> osm_relation (primary or duplicate)
        self.method: dict[str, str] = {}  # qid -> method
        self.duplicate_of: dict[str, str] = {}  # qid -> primary qid
        self.conflicts: list[dict] = []
        self.ambiguous: dict[str, str] = {}  # qid -> note
        self.scores: dict[str, float] = {}  # qid -> fuzzy similarity
        self.all_qids = set(wd["qid"])

    # ---------------------------------------------------------------- helpers
    def _rank(self, qids):
        """Primary item first: not a former VDC item (those describe the pre-2017 unit), then most
        sitelinks, then most statements, then oldest QID."""
        w = self.wd.loc[list(qids)]
        if "is_vdc" not in w:
            w = w.assign(is_vdc=False)
        w = w.assign(vdc=w["is_vdc"].astype(str) == "True")
        return list(w.sort_values(["vdc", "n_sitelinks", "n_statements", "qnum"],
                                  ascending=[True, False, False, True]).index)

    def _assign(self, pairs: list[tuple[str, str]], method: str) -> None:
        """Apply one pass. pairs = (osm_relation, qid) candidates."""
        by_osm: dict[str, set[str]] = {}
        for rel, q in pairs:
            if method in STRONG and not self._plausible(rel, q):
                # An identifier link whose names AND districts both disagree is more likely a
                # wrong tag (OSM Khandadevi tagged with Bigu's QID) than a real match.
                self.conflicts.append({"qid": q, "osm_relation": rel, "method": method,
                                       "reason": "names_and_districts_disagree"})
                continue
            if q in self.osm_of:
                if self.osm_of[q] != rel and method in STRONG:
                    self.conflicts.append({"qid": q, "osm_relation": rel, "method": method,
                                           "reason": f"qid already linked to {self.osm_of[q]} by {self.method[q]}"})
                continue
            by_osm.setdefault(rel, set()).add(q)

        # A qid offered to several boundaries in a name pass is ambiguous: leave it.
        if method not in STRONG:
            seen: dict[str, set[str]] = {}
            for rel, qs in by_osm.items():
                for q in qs:
                    seen.setdefault(q, set()).add(rel)
            for q, rels in seen.items():
                if len(rels) > 1:
                    self.ambiguous[q] = f"{method}: " + "|".join(sorted(rels))
                    for rel in rels:
                        by_osm[rel].discard(q)

        for rel, qs in by_osm.items():
            if not qs:
                continue
            ranked = self._rank(qs)
            if rel not in self.qid_of:
                self.qid_of[rel] = ranked[0]
                dupes = ranked[1:]
            else:
                dupes = ranked
            primary = self.qid_of[rel]
            if ranked[0] == primary:
                self.method[primary] = method
                self.osm_of[primary] = rel
            for q in dupes:
                self.osm_of[q], self.method[q], self.duplicate_of[q] = rel, method, primary
                self.ambiguous.pop(q, None)

    def _plausible(self, rel: str, q: str, min_similarity: float = 0.6) -> bool:
        o, w = self.osm.loc[rel], self.wd.loc[q]
        return o["district_qid"] == w["district_qid"] or self.similarity(o, w) >= min_similarity

    def _open_wd(self) -> pd.DataFrame:
        return self.wd[~self.wd.index.isin(self.osm_of)]

    # ---------------------------------------------------------------- passes
    def pass_strong(self) -> None:
        wd_ids = set(self.wd.index)
        tag = [(rel, q) for rel, q in self.osm["wikidata"].dropna().items() if q in wd_ids]
        self._assign(tag, "osm_wikidata_tag")

        osm_ids = set(self.osm.index)
        link = []
        for q, rels in self.wd["osm_relation_link"].dropna().items():
            link += [(r, q) for r in str(rels).split("|") if r in osm_ids]
        self._assign(link, "wikidata_osm_link")

        by_title = {_title(t): q for q, t in self.wd["enwiki_title"].dropna().items()}
        wp = [(rel, by_title[_title(t)]) for rel, t in self.osm["wikipedia"].dropna().items()
              if _title(t) in by_title]
        self._assign(wp, "osm_wikipedia_tag")

    def _name_pairs(self, same_district: bool) -> list[tuple[str, str]]:
        osm_open = self.osm  # boundaries already linked still attract duplicates
        index: dict[tuple, set[str]] = {}
        national: dict[tuple, set[str]] = {}
        for rel, r in osm_open.iterrows():
            for kind in ("lat_keys", "ne_keys"):
                for k in r[kind]:
                    index.setdefault((kind, r["district_qid"], k), set()).add(rel)
                    national.setdefault((kind, k), set()).add(rel)
        pairs = []
        for q, r in self._open_wd().iterrows():
            for kind in ("lat_keys", "ne_keys"):
                for k in r[kind]:
                    if same_district:
                        rels = index.get((kind, r["district_qid"], k), set())
                        if len(rels) == 1:
                            pairs.append((next(iter(rels)), q))
                    else:
                        rels = national.get((kind, k), set())
                        if len(rels) == 1:
                            rel = next(iter(rels))
                            if self.osm.at[rel, "district_qid"] != r["district_qid"]:
                                pairs.append((rel, q))
        return sorted(set(pairs))


    @staticmethod
    def similarity(o: pd.Series, w: pd.Series) -> float:
        """Best string similarity over comparable key pairs. A key that starts with the other
        (Ramdhuni / Ramdhunibasi, Bimsen / Bimsentapa) counts as 0.9."""
        latin_o, latin_w = o["lat_keys"] | o["rom_keys"], w["lat_keys"] | w["rom_keys"]
        pairs = [(a, b) for a in latin_o for b in latin_w] + [(a, b) for a in o["ne_keys"] for b in w["ne_keys"]]
        best = 0.0
        for a, b in pairs:
            short, long_ = sorted((a, b), key=len)
            if len(short) >= 4 and long_.startswith(short):
                best = max(best, 0.9)
            best = max(best, SequenceMatcher(None, a, b).ratio())
        return best

    def pass_fuzzy(self, same_district: bool) -> None:
        osm_open = self.osm[~self.osm.index.isin(self.qid_of)]
        wd_open = self._open_wd()
        threshold = FUZZY_SAME if same_district else FUZZY_NATIONAL
        best_for_osm: dict[str, tuple[float, str]] = {}
        best_for_wd: dict[str, tuple[float, str]] = {}
        for rel, o in osm_open.iterrows():
            cands = wd_open[wd_open["district_qid"] == o["district_qid"]] if same_district else wd_open
            for q, w in cands.iterrows():
                sc = self.similarity(o, w)
                if sc < threshold:
                    continue
                if sc > best_for_osm.get(rel, (0.0, ""))[0]:
                    best_for_osm[rel] = (sc, q)
                if sc > best_for_wd.get(q, (0.0, ""))[0]:
                    best_for_wd[q] = (sc, rel)
        pairs = [(rel, q) for rel, (_, q) in best_for_osm.items() if best_for_wd[q][1] == rel]
        method = "fuzzy_same_district" if same_district else "fuzzy_other_district"
        self.scores.update({q: round(best_for_wd[q][0], 3) for _, q in pairs})
        self._assign(pairs, method)

    def run(self) -> "Linker":
        self.pass_strong()
        self._assign(self._name_pairs(same_district=True), "name_same_district")
        self.pass_fuzzy(same_district=True)
        self._assign(self._name_pairs(same_district=False), "name_other_district")
        self.pass_fuzzy(same_district=False)
        return self

    # ---------------------------------------------------------------- outputs
    def _confidence(self, method: str | None) -> str | None:
        return None if not method else ("needs_review" if method in REVIEW else "high")

    def _tag_status(self, tag, qid) -> str | None:
        """What the OSM boundary's own wikidata= tag points to."""
        if not isinstance(tag, str):
            return None
        if tag == qid:
            return "agrees"
        if tag in set(self.dissolved["qid"]):
            return "dissolved_item"
        if tag in self.wd.index:
            return "other_palika_item"
        return "not_a_palika_item"

    def links(self) -> pd.DataFrame:
        rows = []
        for rel, o in self.osm.iterrows():
            q = self.qid_of.get(rel)
            w = self.wd.loc[q] if q else None
            m = self.method.get(q) if q else None
            rows.append({
                "osm_relation": rel,
                "has_osm_boundary": o.get("has_osm_boundary"),
                "pcode": o.get("pcode"),
                "official_name": o.get("official_name"),
                "official_type": o.get("official_type"),
                "iou": o.get("iou"),
                "osm_name": _s(o.get("name_en")) or _s(o.get("name")),
                "osm_name_ne": o.get("name_ne"),
                "osm_district_qid": o.get("osm_district_qid"),
                "district_qid": o["district_qid"],
                "district_name": o["district_name"],
                "province_qid": o["province_qid"],
                "province_name": o["province_name"],
                "qid": q,
                "match_method": m,
                "similarity": self.scores.get(q) if q else None,
                "confidence": self._confidence(m),
                "wd_label_en": w["label_en"] if q else None,
                "wd_label_ne": w["label_ne"] if q else None,
                "wd_district_qid": w["district_qid"] if q else None,
                "wd_district_name": w["district_name"] if q else None,
                "enwiki_title": w["enwiki_title"] if q else None,
                "duplicate_qids": "|".join(sorted(d for d, p in self.duplicate_of.items() if p == q)) if q else "",
                "osm_wikidata_tag": o.get("wikidata"),
                "osm_tag_status": self._tag_status(o.get("wikidata"), q),
            })
        return pd.DataFrame(rows)

    def wikidata_status(self) -> pd.DataFrame:
        rows = []
        for q, w in self.wd.iterrows():
            if q in self.duplicate_of:
                status = "duplicate"
            elif q in self.osm_of:
                status = "matched"
            else:
                status = "unmatched"
            m = self.method.get(q)
            rows.append({
                "qid": q, "label_en": w["label_en"], "label_ne": w["label_ne"],
                "district_qid": w["district_qid"], "district_name": w["district_name"],
                "status": status, "osm_relation": self.osm_of.get(q), "match_method": m,
                "similarity": self.scores.get(q), "confidence": self._confidence(m),
                "duplicate_of": self.duplicate_of.get(q), "ambiguous": self.ambiguous.get(q),
                "n_sitelinks": w["n_sitelinks"], "n_statements": w["n_statements"],
            })
        for _, w in self.dissolved.iterrows():
            rows.append({"qid": w["qid"], "label_en": w["label_en"], "label_ne": w["label_ne"],
                         "district_qid": w.get("district_qid"), "district_name": w.get("district_name"),
                         "status": "dissolved"})
        return pd.DataFrame(rows)

    def review(self, links: pd.DataFrame, status: pd.DataFrame) -> pd.DataFrame:
        """Districts with leftovers on both sides: likely renamed palikas or names too
        different to match automatically. A person decides; nothing is linked from here."""
        osm_left = links[links["qid"].isna()]
        wd_left = status[status["status"] == "unmatched"]
        rows = []
        for d, g in osm_left.groupby("district_qid"):
            items = wd_left[wd_left["district_qid"] == d]
            rows.append({
                "district_qid": d,
                "district_name": g["district_name"].iloc[0],
                "osm_boundaries": "; ".join(f"{n} ({r})" for n, r in zip(g["osm_name"], g["osm_relation"], strict=True)),
                "wikidata_items": "; ".join(
                    f"{_s(a) or _s(b)} ({q})" for a, b, q in zip(items["label_en"], items["label_ne"], items["qid"], strict=True)
                ),
            })
        return pd.DataFrame(rows, columns=["district_qid", "district_name", "osm_boundaries", "wikidata_items"])


def reference_units(osm: pd.DataFrame, hdx: pd.DataFrame, districts: pd.DataFrame) -> pd.DataFrame:
    """The 753 official local levels as the units to link. Each carries its OSM boundary if
    there is one (linked by area overlap in parse_hdx); the few with no OSM boundary get an
    id 'hdx:<pcode>'. District and province are the official ones; the OSM-derived district is
    kept as osm_district_qid so the two can be compared."""
    local = hdx[hdx["official_type"] != "protected_area"].rename(columns={
        "district_qid": "official_district_qid", "district_name": "official_district_name"})
    official = local[["pcode", "official_name", "official_type", "official_district_qid",
                      "official_district_name", "osm_relation", "iou"]]
    units = osm.rename(columns={"district_qid": "osm_district_qid", "district_name": "osm_district_name"})
    units = units.merge(official, on="osm_relation", how="left")
    missing = official[official["osm_relation"].isna()].assign(osm_relation=lambda d: "hdx:" + d["pcode"])
    units = pd.concat([units, missing], ignore_index=True)
    units["has_osm_boundary"] = ~units["osm_relation"].str.startswith("hdx:")
    # Reference district: official where known, else OSM geometry.
    units["district_qid"] = units["official_district_qid"].fillna(units["osm_district_qid"])
    d = districts.set_index("district_qid")
    units["district_name"] = units["district_qid"].map(d["district_name"])
    units["province_qid"] = units["district_qid"].map(d["province_qid"])
    units["province_name"] = units["district_qid"].map(d["province_name"])
    return units


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame]:
    osm = pd.read_csv(C.INTERIM / "osm_palikas.csv", encoding="utf-8", dtype=str)
    tags = pd.read_csv(C.RAW_OSM / "osm_units.csv", encoding="utf-8", dtype=str)[["osm_relation", "wikipedia"]]
    osm = osm.merge(tags, on="osm_relation", how="left")
    hdx = pd.read_csv(C.INTERIM / "hdx_units.csv", encoding="utf-8", dtype=str)
    districts = pd.read_csv(C.INTERIM / "districts_reference.csv", encoding="utf-8", dtype=str)
    wd = pd.read_csv(C.INTERIM / "wikidata_palikas.csv", encoding="utf-8", dtype=str)
    return reference_units(osm, hdx, districts), wd


def _table(header: list[str], rows) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
            *["| " + " | ".join("" if pd.isna(v) else str(v) for v in r) + " |" for r in rows], ""]


def summary_md(links: pd.DataFrame, status: pd.DataFrame, conflicts: pd.DataFrame, review: pd.DataFrame) -> str:
    linked = links["qid"].notna()
    moved = links[linked & (links["wd_district_qid"] != links["district_qid"])]
    lines = [
        "# Day 3 summary: entity matching (OSM boundary <-> Wikidata item)",
        "",
        "Generated by `python -m src.match.link`. Matching only links records; judging them is Day 4.",
        "",
        f"- reference units: **{len(links)}** official local levels (HDX register), of which "
        f"{links['has_osm_boundary'].sum()} have an OSM boundary",
        f"- linked to a Wikidata item: **{linked.sum()}**; not linked: **{(~linked).sum()}**",
        f"- links marked needs_review (fuzzy or cross-district): **{(links['confidence'] == 'needs_review').sum()}**",
        f"- strong-key conflicts: **{len(conflicts)}**",
        "",
        *_table(["Match method", "Boundaries"], links.loc[linked, "match_method"].value_counts().items()),
        *_table(["Wikidata item status", "Items"], status["status"].value_counts().items()),
        *_table(["What the OSM wikidata= tag points to", "Boundaries"], links["osm_tag_status"].value_counts().items()),
        f"## Items whose Wikidata district differs from the OSM boundary's ({len(moved)})",
        "",
        "Items with no current district (no statement, or only a pre-2017 district) are counted below.",
        "",
        *_table(["Boundary", "OSM district", "Item", "Wikidata label", "Wikidata district", "Method"],
                [(r.osm_name, r.district_name, r.qid, r.wd_label_en if isinstance(r.wd_label_en, str) else r.wd_label_ne,
                  r.wd_district_name if isinstance(r.wd_district_name, str) else "none", r.match_method)
                 for r in moved.sort_values(["wd_district_name", "district_name"]).itertuples()
                 if isinstance(r.wd_district_name, str)]),
        f"Plus {moved['wd_district_name'].isna().sum()} matched items with no current district.",
        "",
        f"## Districts with unmatched records on both sides ({len(review)}) - see match_review.csv",
        "",
        *_table(["District", "OSM boundaries", "Wikidata items"],
                review[review["wikidata_items"] != ""][["district_name", "osm_boundaries", "wikidata_items"]].values),
    ]
    return "\n".join(lines)


def main() -> None:
    osm, wd = load_inputs()
    lk = Linker(osm, wd).run()
    links, status = lk.links(), lk.wikidata_status()
    review = lk.review(links, status)
    conflicts = pd.DataFrame(lk.conflicts, columns=["qid", "osm_relation", "method", "reason"])
    links.to_csv(C.INTERIM / "palika_links.csv", index=False, encoding="utf-8")
    status.to_csv(C.INTERIM / "wikidata_status.csv", index=False, encoding="utf-8")
    conflicts.to_csv(C.INTERIM / "match_conflicts.csv", index=False, encoding="utf-8")
    review.to_csv(C.INTERIM / "match_review.csv", index=False, encoding="utf-8")
    md = summary_md(links, status, conflicts, review)
    (C.INTERIM / "DAY3_SUMMARY.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
