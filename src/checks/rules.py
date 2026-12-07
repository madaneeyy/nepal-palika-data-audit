"""Day 4 - data-quality rules. Each rule takes the audit context and returns findings.

A finding is one problem in one source about one palika (or one item / district):
  severity   error    the source contradicts the reference value
             stale    the value is dated and out of date (2011 census, pre-2022 province name)
             gap      a value or reference is missing
             variant  only the spelling differs (reported for RQ3, not counted as an error)
  cause      wrong | outdated | naming | missing | duplicate | unclear
  confidence high          the reference is the official register (or OSM geometry, or >= 3
                           agreeing sources), and the palika <-> item link is high confidence
             needs_review  anything else; kept out of headline numbers and edits

Reference values: the official register (Survey Department, via HDX COD-AB) gives the list of
753 local levels, their names, type, district and province; the National Statistics Office's
2021 census gives each local level's population and number of wards. Where the register is
silent, district comes from OSM geometry and type from a vote across sources.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher

import pandas as pd

from src.transform.text import name_key, name_similarity, nepali_key

CURRENT_CENSUS = 2021
NAME_VARIANT = 0.75  # name-key similarity at or above which a name is a spelling variant
POP_MATCH = 0.005  # a 2021 value within 0.5% of the census counts as the census figure (rounding)
POP_SMALL = 0.05  # 0.5-5% off: cause unclear (e.g. preliminary results); 5% or more: wrong
PROVINCE_NUMBERS = {  # pre-2022 numbered names -> current names
    "1": "Koshi", "2": "Madhesh", "3": "Bagmati", "4": "Gandaki",
    "5": "Lumbini", "6": "Karnali", "7": "Sudurpashchim",
}
DEVANAGARI = re.compile(r"[ऀ-ॿ]")
REF_RANK = {"sourced": 2, "imported": 1, "none": 0}


@dataclass
class Context:
    base: pd.DataFrame  # one row per OSM boundary: links + wd_* + wp_* + osm_* columns
    status: pd.DataFrame  # wikidata_status.csv
    wikidata: pd.DataFrame  # wikidata_palikas.csv (all items)
    references: pd.DataFrame  # statement_references.csv
    district_items: set[str]  # every Wikidata district item, canonical or not
    provinces: pd.DataFrame  # province_qid, province_name
    review_districts: set[str]  # districts with leftovers on both sides after matching
    district_tag_fixes: dict[str, str]
    district_names: dict[str, str]
    type_ref: dict[str, tuple[str | None, int]] = field(default_factory=dict)  # osm_relation -> (type, votes)


def _s(v) -> str:
    return v if isinstance(v, str) else ""


def _num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(f) else f


def _year(v) -> int | None:
    m = re.match(r"(\d{4})", _s(v) or str(v or ""))
    return int(m.group(1)) if m else None


def finding(r: pd.Series | None, check: str, source: str, severity: str, cause: str, confidence: str,
            value=None, expected=None, note: str = "", qid: str | None = None, field_: str = "") -> dict:
    r = r if r is not None else pd.Series(dtype=object)
    return {
        "check": check, "source": source, "field": field_, "severity": severity, "cause": cause,
        "confidence": confidence,
        "pcode": r.get("pcode"), "osm_relation": r.get("osm_relation"), "qid": qid or r.get("qid"),
        "palika": _s(r.get("official_name")) or _s(r.get("wd_label_en")) or _s(r.get("osm_name"))
                  or _s(r.get("wd_label_ne")),
        "district_qid": r.get("district_qid"), "district_name": r.get("district_name"),
        "province_name": r.get("province_name"), "palika_type": r.get("ref_type"),
        "value": value, "expected": expected, "note": note,
    }


def has_article(r: pd.Series) -> bool:
    """A real English Wikipedia article about the palika (not a redirect to a district)."""
    return isinstance(r.get("wp_title"), str) and r.get("wp_redirect_to_non_palika") != "True"


def has_osm(r: pd.Series) -> bool:
    return r.get("has_osm_boundary") != "False"


def link_ok(r: pd.Series) -> bool:
    return r.get("confidence") == "high"


# ------------------------------------------------------------------ type reference
def type_votes(r: pd.Series) -> dict[str, str | None]:
    """Type signals per source. Wikidata classes only vote when there is exactly one."""
    wd_types = [t for t in _s(r.get("wd_current_types")).split("|") if t]
    return {
        "osm_name": _s(r.get("osm_type_from_ne")) or _s(r.get("osm_type_from_en")) or None,
        "wikidata_class": wd_types[0] if len(wd_types) == 1 else None,
        "wikidata_label": _s(r.get("wd_type_from_ne")) or None,
        "wikipedia_infobox": _s(r.get("wp_type")) or None,
        "wikipedia_native_name": _s(r.get("wp_type_from_ne")) or None,
    }


def reference_type(r: pd.Series) -> tuple[str | None, int]:
    counts = Counter(v for v in type_votes(r).values() if v).most_common()
    if not counts or counts[0][1] < 2 or (len(counts) > 1 and counts[1][1] == counts[0][1]):
        return None, counts[0][1] if counts else 0
    return counts[0]


# ------------------------------------------------------------------ province text
def resolve_province(text: str, provinces: pd.DataFrame) -> tuple[str | None, bool]:
    """Wikipedia province text -> (province_qid, uses_old_numbered_name)."""
    t = _s(text)
    m = re.search(r"(?:province|pradesh)\s*(?:no\.?|number)?\s*([1-7])\b", t, re.I)
    old = bool(m)
    if m:
        t = PROVINCE_NUMBERS[m.group(1)]
    k = name_key(re.sub(r"pradesh", "", t, flags=re.I))
    if not k:
        return None, old
    best, score = None, 0.0
    for qid, name in zip(provinces["province_qid"], provinces["province_name"], strict=True):
        s = SequenceMatcher(None, k, name_key(name)).ratio()
        if s > score:
            best, score = qid, s
    return (best, old) if score >= 0.8 else (None, old)


# ------------------------------------------------------------------ rules
def check_items(ctx: Context) -> list[dict]:
    """Item-level problems: duplicates, items with no boundary, dissolved-but-current."""
    out = []
    base_by_rel = ctx.base.set_index("osm_relation")
    wd_all = ctx.wikidata
    vdc_items = set(wd_all.loc[wd_all["is_vdc"].astype(str) == "True", "qid"]) if "is_vdc" in wd_all else set()
    for _, s in ctx.status.iterrows():
        r = base_by_rel.loc[s["osm_relation"]].copy() if isinstance(s.get("osm_relation"), str) else pd.Series(
            {"wd_label_en": s["label_en"], "wd_label_ne": s["label_ne"], "district_qid": s["district_qid"],
             "district_name": s["district_name"]})
        if isinstance(s.get("osm_relation"), str):
            r["osm_relation"] = s["osm_relation"]
            r["wd_label_en"] = s["label_en"]
        if s["status"] == "duplicate":
            vdc = [q for q in (s["qid"], s["duplicate_of"]) if q in vdc_items]
            if vdc:
                # Not a duplicate: the pre-2017 VDC item was also given the palika class. Merging
                # would erase the old unit; the fix is to take the palika class off the VDC item.
                other = s["duplicate_of"] if vdc[0] == s["qid"] else s["qid"]
                out.append(finding(r, "vdc_item_with_palika_class", "wikidata", "error", "outdated",
                                   s["confidence"], value=vdc[0], expected=f"palika item is {other}", qid=vdc[0],
                                   note="former VDC item also typed as a current palika; do not merge"))
            else:
                out.append(finding(r, "duplicate_item", "wikidata", "error", "duplicate", s["confidence"],
                                   value=s["qid"], expected=f"merge with {s['duplicate_of']}", qid=s["qid"],
                                   note=f"matched by {s['match_method']}"))
        elif s["status"] == "unmatched":
            out.append(finding(r, "item_not_an_official_local_level", "wikidata", "error", "unclear", "needs_review",
                               value=s["qid"], qid=s["qid"],
                               note="typed as a current palika but matches no official local level: old entity, duplicate or rename?"))
    wd = ctx.wikidata
    contradictory = wd[(wd["looks_dissolved"] == "True") & wd["current_types"].notna()]
    for _, w in contradictory.iterrows():
        out.append(finding(pd.Series({"wd_label_en": w["label_en"]}), "dissolved_but_current_class", "wikidata",
                           "error", "outdated", "high", value=w["current_types"], qid=w["qid"],
                           note="has a dissolution date (P576) but a current palika class"))
    return out


def check_osm(ctx: Context) -> list[dict]:
    out = []
    for _, r in ctx.base.iterrows():
        if not has_osm(r):
            out.append(finding(r, "osm_missing_boundary", "osm", "gap", "missing", "high",
                               note="official local level with no OSM boundary"))
            if not isinstance(r.get("qid"), str):
                out.append(finding(r, "no_wikidata_item", "wikidata", "gap", "missing", "high"))
            continue
        if isinstance(r.get("osm_district_qid"), str) and r["osm_district_qid"] != r["district_qid"]:
            out.append(finding(r, "district_conflict", "osm", "error", "wrong", "high",
                               value=r["osm_district_qid"], expected=r["district_qid"]))
        if (_num(r.get("iou")) or 1) < 0.8:
            out.append(finding(r, "boundary_differs_from_official", "osm", "error", "unclear", "needs_review",
                               value=f"IoU {r.get('iou')}", note="OSM polygon overlaps the official one by < 80%"))
        tag = r.get("osm_tag_status")
        if tag in ("other_palika_item", "not_a_palika_item", "dissolved_item"):
            cause = "outdated" if tag == "dissolved_item" else "wrong"
            out.append(finding(r, "osm_wrong_wikidata_tag", "osm", "error", cause, "high", field_="wikidata",
                               value=r["osm_wikidata_tag"], expected=r.get("qid"), note=tag))
        elif not isinstance(r.get("osm_wikidata_tag"), str):
            out.append(finding(r, "osm_no_wikidata_tag", "osm", "gap", "missing", "high", field_="wikidata",
                               expected=r.get("qid")))
        if _num(r.get("osm_ward_count")) == 0:
            out.append(finding(r, "osm_no_wards", "osm", "gap", "missing", "high", field_="wards"))
        if not isinstance(r.get("qid"), str):
            unclear = r["district_qid"] in ctx.review_districts
            out.append(finding(r, "no_wikidata_item", "wikidata", "gap", "unclear" if unclear else "missing",
                               "needs_review" if unclear else "high",
                               note="unmatched items in the same district: possibly renamed" if unclear else ""))
    for wrong, right in ctx.district_tag_fixes.items():
        out.append(finding(pd.Series({"district_qid": right, "district_name": ctx.district_names.get(right),
                                      "osm_name": ctx.district_names.get(right)}),
                           "osm_district_wrong_wikidata_tag", "osm", "error", "outdated", "high", field_="wikidata",
                           value=wrong, expected=right, note="district boundary tagged with the pre-2017 district"))
    return out


def check_district(ctx: Context) -> list[dict]:
    out = []
    for _, r in ctx.base[ctx.base["qid"].notna()].iterrows():
        osm_d = r["district_qid"]
        wp_agrees = r.get("wp_district_qid") == osm_d
        wd_agrees = r.get("wd_district_qid") == osm_d
        # Wikidata
        if _num(r.get("wd_district_links")) == 0:
            out.append(finding(r, "district_missing", "wikidata", "gap", "missing",
                               "high" if link_ok(r) or wp_agrees else "needs_review", field_="P131", expected=osm_d))
        elif not isinstance(r.get("wd_district_qid"), str) and _s(r.get("wd_noncanonical_district_links")):
            out.append(finding(r, "district_pre2017", "wikidata", "error", "outdated",
                               "high" if link_ok(r) or wp_agrees else "needs_review", field_="P131",
                               value=r["wd_noncanonical_district_links"], expected=osm_d))
        elif isinstance(r.get("wd_district_qid"), str) and not wd_agrees:
            out.append(finding(r, "district_conflict", "wikidata", "error", "wrong",
                               "high" if link_ok(r) or wp_agrees else "needs_review", field_="P131",
                               value=r["wd_district_qid"], expected=osm_d,
                               note=f"Wikidata: {r.get('wd_district_name')}; OSM: {r['district_name']}"
                                    + ("; Wikipedia agrees with OSM" if wp_agrees else "")))
        # Wikipedia
        if not has_article(r):
            continue
        how = r.get("wp_district_resolved_by")
        conf = "high" if link_ok(r) or wd_agrees else "needs_review"
        if how == "empty":
            out.append(finding(r, "district_missing", "wikipedia", "gap", "missing", conf, expected=osm_d))
        elif isinstance(r.get("wp_district_noncanonical_qid"), str) and not isinstance(r.get("wp_district_qid"), str):
            out.append(finding(r, "district_pre2017", "wikipedia", "error", "outdated", conf,
                               value=r.get("wp_district_text"), expected=r["district_name"]))
        elif how == "unresolved":
            out.append(finding(r, "district_unreadable", "wikipedia", "error", "unclear", "needs_review",
                               value=r.get("wp_district_text"), expected=r["district_name"]))
        elif isinstance(r.get("wp_district_qid"), str) and not wp_agrees:
            out.append(finding(r, "district_conflict", "wikipedia", "error", "wrong", conf,
                               value=r.get("wp_district_name"), expected=r["district_name"]))
    return out


def check_province(ctx: Context) -> list[dict]:
    out = []
    for _, r in ctx.base[ctx.base.apply(has_article, axis=1)].iterrows():
        text = _s(r.get("wp_province_text"))
        if not text:
            continue  # province is optional in the infobox; not counted as a gap
        qid, old = resolve_province(text, ctx.provinces)
        if qid is None:
            continue
        if qid != r["province_qid"]:
            out.append(finding(r, "province_conflict", "wikipedia", "error", "wrong",
                               "high" if link_ok(r) else "needs_review", value=text, expected=r["province_name"]))
        elif old:
            out.append(finding(r, "province_old_name", "wikipedia", "stale", "outdated", "high",
                               value=text, expected=r["province_name"]))
    return out


def check_type(ctx: Context) -> list[dict]:
    out = []
    for _, r in ctx.base.iterrows():
        ref, votes = ctx.type_ref[r["osm_relation"]]
        if ref is None:
            continue
        conf = "high" if votes >= 3 and (link_ok(r) or not isinstance(r.get("qid"), str)) else "needs_review"
        v = type_votes(r)
        if v["osm_name"] and v["osm_name"] != ref:
            out.append(finding(r, "type_conflict", "osm", "error", "wrong", conf, field_="name",
                               value=v["osm_name"], expected=ref))
        wd_types = [t for t in _s(r.get("wd_current_types")).split("|") if t]
        if isinstance(r.get("qid"), str) and wd_types and wd_types != [ref]:
            out.append(finding(r, "type_conflict", "wikidata", "error", "wrong", conf, field_="P31",
                               value="|".join(wd_types), expected=ref,
                               note="several current palika classes" if len(wd_types) > 1 else ""))
        if v["wikipedia_infobox"] and v["wikipedia_infobox"] != ref:
            out.append(finding(r, "type_conflict", "wikipedia", "error", "wrong", conf, field_="type",
                               value=v["wikipedia_infobox"], expected=ref))
    return out


def check_wards(ctx: Context) -> list[dict]:
    """Ward counts against the official count (NSO census 2021 ward tables)."""
    out = []
    for _, r in ctx.base.iterrows():
        official = _num(r.get("nso_wards"))
        if not official:
            continue
        osm_n = _num(r.get("osm_ward_count"))
        if has_osm(r) and osm_n is not None and osm_n != official:
            fewer = osm_n < official
            out.append(finding(r, "ward_count_differs_from_official", "osm", "gap" if fewer else "error",
                               "missing" if fewer else "wrong", "high", field_="wards",
                               value=int(osm_n), expected=int(official),
                               note="OSM has fewer ward polygons than official wards" if fewer
                               else "more ward polygons attributed than official wards"))
        wp_n = _num(r.get("wp_wards"))
        if has_article(r) and wp_n is not None and wp_n != official:
            conf = "high" if link_ok(r) and r.get("wp_wards_from") == "infobox" else "needs_review"
            out.append(finding(r, "ward_count_differs_from_official", "wikipedia", "error", "unclear", conf,
                               field_="wards", value=int(wp_n), expected=int(official),
                               note=f"from the {r.get('wp_wards_from')}"))
    return out


def _population_vs_census(r: pd.Series, source: str, pop: float, year: int | None, conf: str) -> dict | None:
    """A value dated 2021 compared with the official census figure."""
    official = _num(r.get("nso_population"))
    if not official or year != CURRENT_CENSUS:
        return None
    diff = (pop - official) / official
    if abs(diff) < POP_MATCH:
        return None
    small = abs(diff) < POP_SMALL
    return finding(r, "population_differs_from_census", source, "error", "unclear" if small else "wrong", conf,
                   field_="population", value=int(pop), expected=int(official),
                   note=f"{diff:+.1%} vs NSO 2021" + ("; possibly preliminary results" if small else ""))


def check_population(ctx: Context) -> list[dict]:
    out = []
    for _, r in ctx.base[ctx.base["qid"].notna()].iterrows():
        conf = "high" if link_ok(r) else "needs_review"
        wd_pop, wd_year = _num(r.get("wd_population")), _year(r.get("wd_population_date"))
        wp_pop, wp_year = _num(r.get("wp_population")), _num(r.get("wp_population_year"))
        official = r.get("nso_population")
        if wd_pop is None:
            out.append(finding(r, "population_missing", "wikidata", "gap", "missing", conf, field_="P1082",
                               expected=official))
        elif wd_year is None:
            out.append(finding(r, "population_undated", "wikidata", "gap", "missing", conf, field_="P585",
                               value=int(wd_pop), expected=official))
        elif wd_year < CURRENT_CENSUS:
            out.append(finding(r, "population_outdated", "wikidata", "stale", "outdated", conf, field_="P1082",
                               value=f"{int(wd_pop)} ({wd_year})", expected=official))
        elif f := _population_vs_census(r, "wikidata", wd_pop, wd_year, conf):
            out.append(f)
        if not has_article(r):
            continue
        if wp_pop is None:
            out.append(finding(r, "population_missing", "wikipedia", "gap", "missing", conf, expected=official))
        elif wp_year is None:
            out.append(finding(r, "population_undated", "wikipedia", "gap", "missing", conf, value=int(wp_pop),
                               expected=official))
        elif wp_year < CURRENT_CENSUS:
            out.append(finding(r, "population_outdated", "wikipedia", "stale", "outdated", conf,
                               value=f"{int(wp_pop)} ({int(wp_year)})", expected=official))
        elif f := _population_vs_census(r, "wikipedia", wp_pop, int(wp_year), conf):
            out.append(f)
    return out


def check_links(ctx: Context) -> list[dict]:
    """Cross-source links and spelling variants."""
    out = []
    for _, r in ctx.base[ctx.base["qid"].notna()].iterrows():
        conf = "high" if link_ok(r) else "needs_review"
        if not isinstance(r.get("wp_title"), str):
            out.append(finding(r, "no_wikipedia_article", "wikipedia", "gap", "missing", conf))
        elif r.get("wp_redirect_to_non_palika") == "True":
            out.append(finding(r, "wikipedia_link_to_other_topic", "wikidata", "error", "wrong", conf,
                               field_="enwiki sitelink", value=r.get("wp_requested_title"), expected="palika article",
                               note=f"redirects to '{r['wp_title']}'"))
        elif r.get("wp_redirected") == "True":
            out.append(finding(r, "wikipedia_link_is_redirect", "wikidata", "stale", "outdated", conf,
                               field_="enwiki sitelink", value=r.get("wp_requested_title"), expected=r["wp_title"],
                               note="sitelink uses an old name that now redirects"))
    return out


def check_names(ctx: Context) -> list[dict]:
    """Each source's name against the official name. Spelling-only differences (similarity
    >= NAME_VARIANT) are variants; anything else is an error of unclear cause (a rename or a
    wrong label: Gaur's item is labelled 'Rashtriya Yuva Shakti Sangathan')."""
    out = []
    for _, r in ctx.base[ctx.base["official_name"].notna()].iterrows():
        official = r["official_name"]
        candidates = []
        if has_osm(r):
            candidates.append(("osm", "name", r.get("osm_name"), "high"))
        if isinstance(r.get("qid"), str):
            conf = "high" if link_ok(r) else "needs_review"
            if isinstance(r.get("wd_label_en"), str):
                candidates.append(("wikidata", "label_en", r["wd_label_en"], conf))
            else:
                out.append(finding(r, "english_label_missing", "wikidata", "gap", "missing", conf,
                                   field_="label_en", expected=official))
            if has_article(r):
                candidates.append(("wikipedia", "title", r["wp_title"], conf))
        for source, field_, name, conf in candidates:
            a, b = name_key(official), name_key(name)
            if not b or a == b:
                continue
            sim = name_similarity(a, b)
            if sim >= NAME_VARIANT:
                out.append(finding(r, "name_spelling_differs", source, "variant", "naming", conf, field_=field_,
                                   value=name, expected=official, note=f"similarity {sim:.2f}"))
            else:
                out.append(finding(r, "name_differs_from_official", source, "error", "unclear", conf, field_=field_,
                                   value=name, expected=official, note=f"similarity {sim:.2f}: renamed or wrong?"))
    return out


def check_references(ctx: Context) -> list[dict]:
    """Traceability of the district and population statements on each linked item."""
    out = []
    refs = ctx.references
    district_refs = refs[(refs["property"] == "P131") & refs["value"].isin(ctx.district_items)]
    best = {
        prop: df.assign(rank=df["ref_class"].map(REF_RANK)).groupby("qid")["rank"].max()
        for prop, df in (("P131", district_refs), ("P1082", refs[refs["property"] == "P1082"]))
    }
    labels = {v: k for k, v in REF_RANK.items()}
    for _, r in ctx.base[ctx.base["qid"].notna()].iterrows():
        conf = "high" if link_ok(r) else "needs_review"
        for prop, what in (("P131", "district"), ("P1082", "population")):
            rank = best[prop].get(r["qid"])
            if rank is None or rank == REF_RANK["sourced"]:
                continue  # no statement (reported elsewhere) or properly sourced
            out.append(finding(r, f"{what}_unreferenced" if rank == 0 else f"{what}_reference_wikipedia_only",
                               "wikidata", "gap", "missing", conf, field_=prop, value=labels[rank]))
    return out


def check_osm_name_ne(ctx: Context) -> list[dict]:
    """An OSM Nepali name (name:ne, or name= when it is in Devanagari) is the Nepali name of
    another local level in the same district, and not this one's. Found by the learned matcher
    (src/match/learned.py): Bishrampur's boundary carried Karaiyamai's Nepali name in both tags.
    The Nepali names come from the linked Wikidata items, so the check only runs where the links
    are high confidence."""
    out = []
    base = ctx.base.copy()
    if "osm_name_tag" not in base:
        base["osm_name_tag"] = None
    b = base[base["wd_label_ne"].notna() & (base["confidence"] == "high")]
    b = b.assign(wd_ne=b["wd_label_ne"].map(nepali_key))
    for _, district in b.groupby("district_qid"):
        owner = {}
        for rel, k in zip(district["osm_relation"], district["wd_ne"], strict=True):
            owner.setdefault(k, set()).add(rel)
        for _, r in district.iterrows():
            for field_, col in (("name:ne", "osm_name_ne"), ("name", "osm_name_tag")):
                if not isinstance(r.get(col), str) or not DEVANAGARI.search(r[col]):
                    continue
                k = nepali_key(r[col])
                others = owner.get(k, set()) - {r["osm_relation"]}
                if k and k != r["wd_ne"] and len(others) == 1:
                    other = district[district["osm_relation"] == next(iter(others))].iloc[0]
                    out.append(finding(r, "osm_name_ne_of_other_palika", "osm", "error", "wrong", "high",
                                       field_=field_, value=r[col], expected=r["wd_label_ne"],
                                       note=f"is the Nepali name of {other['official_name']} in the same district"))
    return out


RULES = [check_items, check_osm, check_osm_name_ne, check_district, check_province, check_type, check_wards,
         check_population, check_links, check_names, check_references]


def run_rules(ctx: Context) -> pd.DataFrame:
    # Official type when the register has it (counted as decisive), else the vote.
    ctx.type_ref = {r["osm_relation"]: (r["official_type"], 99) if isinstance(r.get("official_type"), str)
                    else reference_type(r) for _, r in ctx.base.iterrows()}
    ctx.base["ref_type"] = ctx.base["osm_relation"].map(lambda rel: ctx.type_ref[rel][0])
    rows = [f for rule in RULES for f in rule(ctx)]
    df = pd.DataFrame(rows)
    df.insert(0, "finding_id", [f"F{i:04d}" for i in range(1, len(df) + 1)])
    return df
