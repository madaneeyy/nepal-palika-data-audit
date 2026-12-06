"""Day 6 - turn high-confidence findings into a list of manual fixes.

Nothing here edits Wikidata, OpenStreetMap or Wikipedia. The plan says what to change, where,
and which reference to cite; a person makes each edit by hand, and src/fixes/verify.py later
checks the live sources and logs which fixes are in place.

Tier 1 = unambiguous, do first. Tier 2 = needs a look before editing (merges, conflated items,
values with a plausible other explanation).

The plan is frozen once written (fixed findings would otherwise drop out of it on the next
audit run). Use --force to rebuild it.

Outputs (fixes/): fix_plan.csv, FIX_PLAN.md
Run:  python -m src.fixes.plan [--force]
"""

import sys

import pandas as pd

from src.common import config as C

FIXES = C.ROOT / "fixes"
PLAN = FIXES / "fix_plan.csv"

HDX_REF = "https://data.humdata.org/dataset/cod-ab-npl"
NSO_REF = "https://censusresults.nsonepal.gov.np/"
CLASS_OF = {v: k for k, v in C.PALIKA_CLASSES.items()}
TYPE_LABEL = {"rural_municipality": "rural municipality", "municipality": "municipality",
              "sub_metropolitan_city": "sub-metropolitan city", "metropolitan_city": "metropolitan city"}
WD_REF_HOW = (f"Reference: reference URL (P854) = {HDX_REF} (Survey Department of Nepal, COD-AB), "
              "retrieved (P813) = today.")

# Checked by hand on 6 Dec 2026; not produced by a high-confidence rule.
MANUAL = [
    {"tier": 1, "platform": "wikidata", "finding_id": "", "palika": "Gaur", "district": "Rautahat",
     "target": "Q740050",
     "what": "vandalised on 2026-10-02: label/description replaced by an Indian youth organisation, district, "
             "coordinates and image removed, 'organization' class added",
     "how": "Open the item history and restore revision 2530501657 (2026-08-12), the last version before the "
            "vandalism. Then check the English label is 'Gaur' and P31 has no 'organization' (Q43229).",
     "reference": "https://www.wikidata.org/w/index.php?title=Q740050&oldid=2530501657",
     "verify": "wd_not_current|P31|Q43229;wd_current|P131|Q28098;wd_not_current|P17|Q668;wd_current|P17|Q837;wd_label_not|Rashtriya Yuva Shakti Sangathan"},
    {"tier": 2, "platform": "wikidata", "finding_id": "", "palika": "Shuddhodhan / Suddhodhan",
     "district": "Kapilvastu / Rupandehi", "target": "Q97169260",
     "what": "filed under Syangja (P131 Q28448); the register has Shuddhodhan (Kapilvastu, NP0549404) and "
             "Suddhodhan (Rupandehi, NP0548402)",
     "how": "Decide from the item's sitelinks and description which of the two it describes; replace "
            "P131 Syangja with that district. The other unit may need its own item. " + WD_REF_HOW,
     "reference": HDX_REF, "verify": "wd_not_current|P131|Q28448"},
]


def wd_url(q: str) -> str:
    return f"https://www.wikidata.org/wiki/{q}"


def osm_url(rel: str) -> str:
    return f"https://www.openstreetmap.org/relation/{rel}"


def wp_url(title: str) -> str:
    return "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")


def district_labels() -> dict[str, str]:
    d = pd.read_csv(C.RAW / "wikidata" / "districts_wikidata.csv", dtype=str)
    return dict(zip(d["qid"], d["label_en"], strict=True))


def build() -> pd.DataFrame:
    f = pd.read_csv(C.CLEAN / "findings.csv", dtype=str)
    f = f[(f["confidence"] == "high") & (f["severity"] == "error") & f["cause"].isin(["wrong", "outdated", "duplicate"])]
    palikas = pd.read_csv(C.CLEAN / "palikas.csv", dtype=str).set_index("pcode")
    wd = pd.read_csv(C.INTERIM / "wikidata_palikas.csv", dtype=str).set_index("qid")
    dref = pd.read_csv(C.INTERIM / "districts_reference.csv", dtype=str).set_index("district_qid")
    dl = district_labels()
    rows = []

    def add(r, tier, platform, target, what, how, reference, verify):
        rows.append({"tier": tier, "platform": platform, "finding_id": r["finding_id"], "palika": r["palika"],
                     "district": r.get("district_name"), "target": target, "what": what, "how": how,
                     "reference": reference, "verify": verify})

    for _, r in f.iterrows():
        c, q, old, new = r["check"], r["qid"], r["value"], r["expected"]
        if c == "district_pre2017":
            add(r, 1, "wikidata", q, f"located in (P131) {dl.get(old, old)} ({old}), a district split in 2017",
                f"Add P131 = {dl.get(new, new)} ({new}) with a reference. On the old P131 {old} statement add "
                f"end time (P582) = 2017 rather than deleting it, and set the new statement to preferred rank. " + WD_REF_HOW,
                HDX_REF, f"wd_not_current|P131|{old};wd_current|P131|{new}")
        elif c == "district_conflict":
            add(r, 1, "wikidata", q, f"located in (P131) {dl.get(old, old)} ({old}); officially in {dl.get(new, new)}",
                f"Remove P131 = {old} (it was never correct) and add P131 = {dl.get(new, new)} ({new}). " + WD_REF_HOW,
                HDX_REF, f"wd_not_current|P131|{old};wd_current|P131|{new}")
        elif c == "type_conflict" and r["source"] == "wikidata":
            stale = [t for t in old.split("|") if t != new]
            add(r, 1, "wikidata", q, f"instance of (P31) both {' and '.join(TYPE_LABEL[t] for t in old.split('|'))}",
                f"On P31 = {', '.join(CLASS_OF[t] for t in stale)} add end time (P582) = 2017; keep "
                f"P31 = {CLASS_OF[new]} ({TYPE_LABEL[new]}), set it to preferred rank and add a reference. " + WD_REF_HOW,
                HDX_REF, ";".join([*(f"wd_not_current|P31|{CLASS_OF[t]}" for t in stale), f"wd_current|P31|{CLASS_OF[new]}"]))
        elif c == "dissolved_but_current_class":
            cls = [CLASS_OF[t] for t in old.split("|") if t in CLASS_OF]
            add(r, 1, "wikidata", q, f"dissolved item (P576 set, the pre-2017 unit) still typed as {old.replace('_', ' ')}",
                f"Remove P31 = {', '.join(cls)} from this item; the current palika has its own item. If this item holds "
                "the palika's English Wikipedia sitelink, move it to the palika item.",
                "", ";".join(f"wd_not_current|P31|{x}" for x in cls))
        elif c == "vdc_item_with_palika_class":
            other = new.split()[-1]
            cls = [CLASS_OF[t] for t in str(wd.at[q, "current_types"]).split("|") if t in CLASS_OF] if q in wd.index else []
            add(r, 2, "wikidata", q, f"former VDC item also typed as a current palika; the palika item is {other}",
                f"Do not merge. Remove P31 = {', '.join(cls)} from {q} (the VDC). If {q}'s English Wikipedia "
                f"sitelink is the palika article, move it to {other}.",
                "", ";".join(f"wd_not_current|P31|{x}" for x in cls))
        elif c == "duplicate_item":
            other = new.split()[-1]
            add(r, 2, "wikidata", q, f"duplicate of {other} (both describe the current palika)",
                f"Compare the two items; if they describe the same unit, merge {q} into {other} with "
                "Special:MergeItems (keeps all statements and sitelinks).",
                "https://www.wikidata.org/wiki/Special:MergeItems", "wd_redirect")
        elif c == "wikipedia_link_to_other_topic":
            title = wd.at[q, "enwiki_title"] if q in wd.index else old
            add(r, 2, "wikidata", q, f"English Wikipedia sitelink '{title}' redirects to a district article",
                "Find the palika's own article (search enwiki); move the sitelink to it, or remove the redirect "
                "sitelink if there is none.", "", f"wd_sitelink_not|{title}")
        elif c == "osm_wrong_wikidata_tag":
            rel = r["osm_relation"]
            if isinstance(new, str):
                add(r, 1, "osm", f"relation/{rel}", f"wikidata={old} points to {r['note'].replace('_', ' ')}",
                    f"Edit the boundary relation (iD or JOSM): set wikidata={new}. Changeset comment: "
                    "'Fix wikidata tag of local-level boundary'; source: Wikidata.",
                    wd_url(new), f"osm_tag|wikidata|{new}")
            else:
                add(r, 2, "osm", f"relation/{rel}", f"wikidata={old} points to {r['note'].replace('_', ' ')}; "
                    "no matching palika item found", "Find the palika's Wikidata item and set wikidata= to it.",
                    "", f"osm_tag_not|wikidata|{old}")
        elif c == "osm_district_wrong_wikidata_tag":
            rel = dref.at[new, "district_osm"]
            add(r, 1, "osm", f"relation/{rel}", f"district boundary tagged wikidata={old} ({dl.get(old, old)}, pre-2017)",
                f"Set wikidata={new} ({dl.get(new, new)}) on the district relation.", wd_url(new),
                f"osm_tag|wikidata|{new}")
        elif c == "type_conflict" and r["source"] == "osm":
            add(r, 2, "osm", f"relation/{r['osm_relation']}", f"name tags say {TYPE_LABEL[old]}; official type is "
                f"{TYPE_LABEL[new]}", f"Check name, name:en and name:ne against the official name: {r['palika']} "
                f"({TYPE_LABEL[new]}); correct the type word or the whole name.", HDX_REF, "manual")
        elif c == "population_differs_from_census" and r["source"] == "wikipedia":
            title = palikas.at[r["pcode"], "enwiki_title"]
            tier = 1 if float(old) > 3 * float(new) else 2  # an order-of-magnitude slip vs. a different figure
            add(r, tier, "wikipedia", title, f"population {int(old):,}; NSO census 2021: {int(new):,}",
                f"Replace with {int(new):,} (2021) and cite the census: {{{{cite web |url={NSO_REF} |title=National "
                "Population and Housing Census 2021 |publisher=National Statistics Office, Nepal}}. If the article's "
                "figure refers to something else (e.g. a metro area), label it instead.",
                NSO_REF, f"wp_absent|{old}")
        elif c == "type_conflict" and r["source"] == "wikipedia":
            title = palikas.at[r["pcode"], "enwiki_title"]
            add(r, 2, "wikipedia", title, f"article calls it a {TYPE_LABEL[old]}; official type is {TYPE_LABEL[new]}",
                "Correct the type in the infobox and lead, citing the official list.", HDX_REF, "manual")
        # ward_count_differs_from_official (OSM): needs local knowledge of the ward polygons; not planned.

    plan = pd.DataFrame(rows + MANUAL)
    url = {"wikidata": wd_url, "osm": lambda t: osm_url(t.split("/")[1]), "wikipedia": wp_url}
    plan["target_url"] = [url[p](t) for p, t in zip(plan["platform"], plan["target"], strict=True)]
    plan = plan.sort_values(["tier", "platform", "palika"], kind="stable").reset_index(drop=True)
    prefix = {"wikidata": "WD", "osm": "OSM", "wikipedia": "WP"}
    n = plan.groupby("platform").cumcount() + 1
    plan.insert(0, "fix_id", [f"{prefix[p]}{i:02d}" for p, i in zip(plan["platform"], n, strict=True)])
    return plan[["fix_id", "tier", "platform", "palika", "district", "target", "target_url", "what", "how",
                 "reference", "verify", "finding_id"]]


def markdown(plan: pd.DataFrame) -> str:
    lines = ["# Fix plan", "",
             "Generated by `python -m src.fixes.plan` from high-confidence findings. Every edit is made by hand. "
             "After editing, run `python -m src.fixes.verify` to check the live sources and update "
             "`fixes_log.csv`.", "",
             "Rules: Wikidata edits always carry a reference; OpenStreetMap edits are manual, one changeset per "
             "topic, with a clear comment; never merge or delete what you have not looked at.", ""]
    for tier, title in [(1, "Tier 1: unambiguous, do first"), (2, "Tier 2: look before editing")]:
        lines += [f"## {title}", ""]
        for platform, name in [("wikidata", "Wikidata"), ("osm", "OpenStreetMap"), ("wikipedia", "Wikipedia")]:
            p = plan[(plan["tier"] == tier) & (plan["platform"] == platform)]
            if p.empty:
                continue
            lines += [f"### {name} ({len(p)})", ""]
            for _, r in p.iterrows():
                lines += [f"- [ ] **{r['fix_id']}** [{r['palika']}]({r['target_url']}) (`{r['target']}`): {r['what']}.  ",
                          f"  {r['how']}"]
            lines.append("")
    return "\n".join(lines)


def main() -> None:
    if PLAN.exists() and "--force" not in sys.argv:
        print(f"{PLAN} exists (frozen); use --force to rebuild")
        return
    plan = build()
    FIXES.mkdir(exist_ok=True)
    plan.to_csv(PLAN, index=False, encoding="utf-8")
    (FIXES / "FIX_PLAN.md").write_text(markdown(plan), encoding="utf-8")
    print(f"wrote {PLAN}: {len(plan)} fixes")
    print(plan.groupby(["tier", "platform"]).size().to_string())


if __name__ == "__main__":
    main()
