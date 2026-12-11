# How reliable is open data on Nepal's 753 local governments?

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24943845.svg)](https://doi.org/10.5281/zenodo.24943845)

**A cross-source audit of Wikidata, OpenStreetMap and Wikipedia against Nepal's official administrative register, with fixes made upstream and a clean dataset released.**

**Read the 2-page report: [report/REPORT.pdf](report/REPORT.pdf)** ([Markdown version](report/REPORT.md)). Built with `python -m src.analysis.paper`.

Since 2017, Nepal's 753 local governments (palikas) run schools, health posts, local budgets and disaster response. Search engines, apps, researchers and AI models all take their facts about them from three open sources: Wikidata, OpenStreetMap and Wikipedia. These sources disagree, and some records are wrong (for example, Wikidata placed Bijaynagar Rural Municipality in Syangja; it is in Kapilvastu).

## Research questions
1. **Quality:** what share of records is missing, duplicated, outdated or contradictory, and how traceable are they (statements with vs. without a reference)?
2. **Variation:** does data quality differ by province and municipality type?
3. **Causes:** how much of the disagreement comes from out-of-date information, naming variation, or genuinely wrong records?

**Reference data.** The official register of local levels (Survey Department of Nepal, published by UN OCHA on HDX as COD-AB, version 02, valid from 14 March 2024) gives the 753 local levels with their official name, type, district and province. The National Statistics Office's 2021 census results give each local level's population and number of wards (all 753 local levels and 6,743 wards; the two official sources agree on the type of every local level). Against these fields the audit measures **accuracy**. Wikidata and Wikipedia often copy each other, so their agreement alone is never treated as confirmation.

**753 or 775?** The official boundary layer has 775 units, not 753. The pcode shows why: 6 metropolitan cities + 11 sub-metropolitan cities + 276 municipalities + 460 rural municipalities = 753, plus 22 protected areas (Chitwan, Bardiya, Koshi Tappu, Khaptad, Shuklaphanta and others, and the Lumbini development area) mapped as units of their own. The difference is one of definition, not an error.

## What it does
1. cross-checks the three sources for every palika (duplicates, obsolete pre-2017 items, missing items, district/province conflicts, type, ward count, population, references);
2. classifies every finding by severity, cause (outdated / naming / wrong / missing) and confidence;
3. compares error rates across provinces and palika types;
4. fixes high-confidence errors at the source and logs every edit with a link (10 of 38 cite the official register);
5. publishes a clean, linked dataset, and re-runs the audit weekly in CI.

> Status: **complete.** 3,403 findings for 753 local levels; 38 fixes made by hand and verified live; dataset released; audit re-run weekly in CI. Read: [2-page report](report/REPORT.pdf), [full audit report](report/AUDIT_REPORT.md), [learned matching](report/ML_MATCHING.md), [before/after](fixes/BEFORE_AFTER.md). Data: [release/](release/).

## Quick start
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
python run_audit.py --download  # download everything (~160 MB, ~6 min), parse, link, check, report
python run_audit.py             # re-run on the downloaded data (~3 min)
pytest -q                       # offline tests
```

## Pipeline
| Day | Step | Code | Output |
|---|---|---|---|
| 1 | Ingest Wikidata, OSM boundaries and wards, Wikipedia articles | `src/ingest/` | `data/raw/` |
| 2 | Parse and normalise: canonical districts, spatial joins, infobox parsing | `src/transform/` | `data/interim/` |
| 3 | Link OSM boundaries to Wikidata items; flag duplicates, wrong tags, leftovers | `src/match/` | `palika_links.csv`, `wikidata_status.csv`, `match_review.csv` |
| 4 | Run the rules: severity, cause, confidence per finding; reference traceability | `src/checks/` | `findings.csv`, `palikas.csv` |
| 5 | Statistics by province, type and size; figures; audit report; weekly CI re-run | `src/analysis/`, `.github/` | [AUDIT_REPORT.md](report/AUDIT_REPORT.md), `data/clean/analysis/` |
| 6 | Fix confirmed errors on Wikidata; release the clean dataset | `fixes/` | `fixes_log.csv`, dataset |
| 7 | Write-up | `report/` | report |

## Findings so far
Headline (high-confidence findings only; see [FINDINGS_SUMMARY.md](data/clean/FINDINGS_SUMMARY.md)):
- **Traceability is near zero on Wikidata.** Of the district ("located in") statements on linked palika items, 567 cite only "imported from Wikipedia" and 108 cite nothing; across all palika items, just 2 district statements cite a real source.
- **Most disagreement is out-of-date data, not wrong data** (RQ3): 626 outdated findings, 283 spelling variants and 31 wrong values. 450 Wikipedia articles and 67 Wikidata items still give 2011-era populations; 97 articles use the old "Province No. N" names; 9 Wikidata items still sit in pre-2017 districts.
- **Wikidata's old populations look like the wrong entity, not just an old year:** its 2011-dated values sit a median 47% below the 2021 census, while Wikipedia's 2011 figures sit about 2% below. This suggests many describe a pre-2017 village or municipality rather than today's palika (an aggregate observation, not checked item by item).
- **101 of 753 palikas (13%) have at least one error** against the official sources, e.g. Bijaynagar filed under Syangja on Wikidata; Bardibas given 707,994 people on Wikipedia (census: 74,361); Mahalaxmi's OSM boundary named "Lalitpur Metropolitan City" in Nepali; 31 names that differ from the official name (most look like pre-rename names; not individually verified).
- **Where 2021 figures are given, they are mostly right:** 88 of 127 Wikipedia values dated 2021 match the census exactly.
- **Gaps:** 4 local levels have no OSM boundary and 33 OSM boundaries have fewer ward polygons than official wards; 597 linked palikas have no population on Wikidata; 628 OSM boundaries have no Wikidata tag.

Variation (RQ2; full tables and figures in [AUDIT_REPORT.md](report/AUDIT_REPORT.md)):
- **Rural municipalities are the least complete; cities the most often wrong.** 89% of rural municipalities have no population on Wikidata, against 6% of the 17 cities; but 65% of cities have a Wikidata error or out-of-date value, against 9% of rural municipalities. This is partly exposure: a value has to exist to be wrong.
- **Wikipedia staleness depends on the province:** about 47% of articles in Gandaki and Lumbini, about 75% in Koshi, Madhesh and Sudurpashchim.
- **OSM problems concentrate in Lumbini** (22% of local levels, against 4-11% elsewhere).
- Overall error rates do not differ by province once p-values are corrected for the 18 tests run (Holm). Tests use chi-square, or a permutation p-value where cells are small.

Day 1-3 observations:
- **Wikidata has 783 current items for 753 palikas** (duplicates such as Sotang Q137270565 / Q32568183, and pre-2017 entities). **Only 90 have a population value.**
- **50 Wikidata palikas have no district**, and 10 link to a district that no longer exists or is a duplicate item ("Rukum District", split in 2017; "Parasi District").
- **Wikipedia infoboxes hold population for 702 palikas, but 431 of them are 2011 figures** (only 131 use the 2021 census).
- **OpenStreetMap is the most complete source:** 749 of 753 local-level boundaries, all 77 districts and 7 provinces, 6,741 of 6,743 wards. Only 121 local-level boundaries carry a Wikidata ID, so matching must mostly use names within the same district.

- **Matching links 734 of 749 OSM boundaries to a Wikidata item.** 85 of those links are fuzzy or cross-district; they are marked `needs_review` and kept out of headline numbers and edits.
- **Wikidata files two Kapilvastu palikas under Syangja** (Bijaynagar Q97167617, Suddhodhan Q97169260). 45 linked items have no current district.
- **OSM tags carry errors too.** Two boundaries are tagged with another palika's QID (Khandadevi → Bigu; Bhokraha Narsinha → Jantedhunga), 10 point to items that are not palikas, and the Nawalparasi West district boundary is tagged with the pre-2017 undivided district.
- **What looked like duplicates are mostly conflations.** Of 9 high-confidence duplicate pairs, only 3 are true duplicates; in the other 6 a pre-2017 VDC item was also given the new palika's class (and often its Wikipedia sitelink). 85 palika-typed items are also typed as VDCs. Merging them would erase the old units, so the fix plan removes the palika class instead. **Rolpa's boundaries in OSM still carry pre-rename names** (Sukidaha, Duikholi, Suwarnabati).

## Method notes
- **Official register as backbone.** Every OSM boundary is linked to its official unit by area overlap (mutual best, intersection-over-union >= 0.5; median 0.987): 749 of 753 official local levels have an OSM boundary. The 4 without (Sainamaina, Pyuthan, Nepalganj, Duduwa) are a gap in OSM. Wikidata items for exactly these four had looked like orphans until the register showed they are real. Official names are used as extra match keys, which links renamed palikas that OSM or Wikidata still know under an older name.
- **Canonical districts** are the 77 Wikidata items tagged on the OSM district boundaries. Every district reference (QID, Wikipedia link, plain name) is resolved to one of them by `src/transform/districts.py`, with explicit aliases for districts renamed or split in 2017.
- **Matching** (`src/match/link.py`) runs from strongest to weakest evidence: identifier tags (only trusted when names or districts agree), exact names within a district, fuzzy names within a district (including Nepali-only labels via a rough romaniser), then nationally unique names across districts. Every cross-district or fuzzy link is marked `needs_review`; nothing is merged or deleted automatically.
- **Province** is derived spatially from OSM, not copied from any text source.
- **Findings** (`src/checks/rules.py`) each carry a severity (error / stale / gap / variant), a cause (wrong / outdated / naming / missing / duplicate / unclear) and a confidence. District and province references come from OSM geometry; palika type is a vote across five signals; OSM ward counts are trusted only when a palika's wards are numbered 1..n without gaps. Headline numbers use high-confidence findings only.
- **Census linking.** NSO and the Survey Department number districts differently (NSO district 2 is Sankhuwasabha; the register's NP0102 is Panchthar), so census rows are linked by name: 751 of 753 exactly, 2 by close spelling (Melanchi / Melamchi, Manang Ngisyang / Ngisyang). NSO's file spells "Metropolitian" throughout.
- **Validation of the method itself:** counting OSM wards by bounding-box centre produced 57 ward conflicts; attributing wards by name prefix removed 30 of them as artefacts of the method, not the data.
- **Palika type** is read from the Nepali name suffix (गाउँपालिका, नगरपालिका, उपमहानगरपालिका, महानगरपालिका) as well as from Wikidata classes and Wikipedia infoboxes.

## Data sources and licences
| Source | Licence |
|---|---|
| [Wikidata](https://www.wikidata.org) | CC0 |
| [OpenStreetMap](https://www.openstreetmap.org) via the Overpass API | ODbL 1.0, © OpenStreetMap contributors |
| [English Wikipedia](https://en.wikipedia.org) | CC BY-SA 4.0 |
| [Nepal COD-AB on HDX](https://data.humdata.org/dataset/cod-ab-npl) (Survey Department of Nepal; UN OCHA) | CC BY-IGO |
| [NSO census 2021 results](https://censusresults.nsonepal.gov.np/) (National Statistics Office, Government of Nepal) | No licence stated on the site; used with attribution. Check before redistributing. |

## Fixes and dataset release (Day 6)
- **Fix plan.** `python -m src.fixes.plan` turns high-confidence findings into [fixes/FIX_PLAN.md](fixes/FIX_PLAN.md) (47 fixes: tier 1 = unambiguous, tier 2 = look first). It says what to change, where, and which reference to cite. Nothing is edited automatically: Wikidata, OpenStreetMap and Wikipedia edits are made by hand.
- **Vandalism found.** Gaur's Wikidata item (Q740050) was vandalised on 2026-10-02: its label and description were replaced by an Indian youth organisation, and its district, coordinates and image were removed. It had stayed that way for two months. The audit's name check against the official register flagged it.
- **Verification.** `python -m src.fixes.verify` reads the live sources (read-only) and updates [fixes/fixes_log.csv](fixes/fixes_log.csv): the status of each fix and, when it first appears, a link to the revision or changeset. The weekly workflow runs it too.
- **Result.** 36 fixes were made by hand: all 26 tier-1 fixes (13 Wikidata, 12 OpenStreetMap, 1 Wikipedia) and 10 from tier 2 (6 VDC items with a wrong palika class, 4 Wikipedia types). Two more came later, from the new Nepali-name check (see Learned matching below): Bishrampur's OSM name tags (added to the plan) and Mahalaxmi's (a tier-2 item). All 38 are confirmed live. On a full re-download and re-run, high-confidence errors fell from 111 to 81 and local levels with an error from 101 to 75; the 6 VDC fixes will show up on the next run, once the Wikidata Query Service catches up. 10 tier-2 items are left for review (merges, and values that need research). See [fixes/BEFORE_AFTER.md](fixes/BEFORE_AFTER.md).
- **Release.** `python -m src.release.build` writes [release/](release/): `palikas.csv`, `findings.csv`, a Frictionless `datapackage.json` giving each column's source and licence, and a data card. Because it contains OSM-derived data, the release is under ODbL 1.0, with attribution to all sources (see below).

Raw downloads and parsed tables are not committed (`data/raw/`, `data/interim/` are git-ignored); recreate them with `run_day1.py` and `run_day2.py`. The scripts send a descriptive User-Agent and rate-limit their requests. Wikidata edits are made by hand, with a reference where the register supports the value; OpenStreetMap is never edited automatically.

## Learned matching (machine learning check on the linker)
`python -m src.match.learned` re-does the OSM boundary <-> Wikidata item matching as a classifier and measures how well that works, without hand labelling. Results: [report/ML_MATCHING.md](report/ML_MATCHING.md).
- **Weak supervision.** Labels come from independent evidence only: an OSM boundary's `wikidata=` tag or the Wikidata item's own OSM relation ID (P402). Boundaries whose tags this project edited are left out, and no label source is used as a feature. This gives 108 labelled local levels (1,254 candidate pairs).
- **Candidates and features.** Every palika item in the unit's district, plus similarly named items elsewhere. 21 features: name similarity in Latin and Devanagari script, rank and margin within the district, district and type agreement, item completeness. A former-VDC item is not a candidate when a same-named non-VDC item exists in the district: many OSM tags still point at the old VDC item, and leaving them in taught the model to prefer it.
- **Evaluation.** 5-fold cross-validation grouped by local level. A logistic regression ranks the right item first for 108 of 108 labelled units (95% lower bound 96.6%), against 95.4% for the most similar name in the district; gradient boosting does no better. With so few labels a perfect score is weak evidence on its own, and tagged boundaries may be easier than average. The model also gives p >= 0.5 to all 570 exact same-district name links made by the rules.
- **What it found.** The model and the rules disagree on 6 of 747 local levels: in 5, two Wikidata items describe the same palika (4 of them already flagged as duplicates or VDC conflations; Swamikartik Khapar was not). In the sixth, Bishrampur's OSM boundary carried the Nepali name of the neighbouring Karaiyamai (करैयामाई गाउँपालिका) in both `name` and `name:ne`, an error no rule caught; it has been fixed by hand. It is now a rule (`osm_name_ne_of_other_palika`), which also found Mahalaxmi's `name` tag holding Lalitpur's Nepali name (also fixed by hand).

## Repository layout
```
src/common/     config (paths, endpoints, Wikidata class IDs), polite HTTP session, UTF-8 IO
src/ingest/     Day 1: wikidata.py, osm.py, wikipedia.py, summary.py
src/transform/  Day 2: text.py (names, types), wikitext.py (infoboxes), districts.py (resolver),
                parse_osm.py, parse_wikidata.py, parse_wikipedia.py
src/match/      Day 3: link.py (OSM boundary <-> Wikidata item); learned.py (weakly supervised matcher)
src/checks/     Day 4: rules.py (one function per rule), run.py (findings + clean table)
src/analysis/   Day 5: stats.py (rates, Wilson intervals, chi-square / permutation tests, Holm),
                report.py (figures + report/AUDIT_REPORT.md, regenerated on every run)
report/         AUDIT_REPORT.md, ML_MATCHING.md and figures/ (generated)
.github/        ci.yml (lint + tests), weekly-audit.yml (Monday re-download, re-run, verify fixes, commit results)
src/fixes/      Day 6: plan.py (fix plan from findings), verify.py (checks live sources, keeps fixes_log.csv)
src/release/    Day 6: build.py (release/ with datapackage.json and data card)
fixes/          FIX_PLAN.md, fix_plan.csv (frozen), fixes_log.csv
release/        the published dataset (ODbL 1.0)
tests/          offline unit tests (no network)
```

## Licence and citation
Code: [MIT](LICENSE). Dataset in `release/`: ODbL 1.0, with the attributions above. Archived on Zenodo: [doi:10.5281/zenodo.24943845](https://doi.org/10.5281/zenodo.24943845) (all versions; v1.0.0 is [doi:10.5281/zenodo.24943846](https://doi.org/10.5281/zenodo.24943846)). To cite:

> Pandey, M. (2026). *How reliable is open data on Nepal's 753 local governments? A cross-source audit of Wikidata, OpenStreetMap and Wikipedia* (v1.0.0) [Software and dataset]. Zenodo. https://doi.org/10.5281/zenodo.24943845

[CITATION.cff](CITATION.cff) has the same in machine-readable form (GitHub's "Cite this repository" button).
