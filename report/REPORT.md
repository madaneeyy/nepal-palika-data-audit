# How reliable is open data on Nepal's 753 local governments?

*A cross-source audit of Wikidata, OpenStreetMap and Wikipedia*

Madan Pandey

## Why this matters

Since 2017 Nepal has 753 local governments (palikas): metropolitan and sub-metropolitan cities, municipalities and rural municipalities. They run schools, health posts and local budgets. Search engines, apps, researchers and AI systems take their facts about them from three open sources: Wikidata, OpenStreetMap (OSM) and Wikipedia. Nobody had checked how far these sources agree with the official record, so I asked: **RQ1** how common are missing, duplicated, outdated, contradictory and untraceable values in each source; **RQ2** do problem rates differ by province, type and size; **RQ3** are disagreements caused by outdated values, naming differences, or plain errors?

## Data and method

All inputs are free and open. Wikidata was queried with SPARQL (including statement references), OSM boundaries came from the Overpass API, and Wikipedia infoboxes from the MediaWiki API. Two official references serve as ground truth: the Survey Department's register of administrative units (COD-AB, via OCHA HDX) for names, types and districts, and the National Statistics Office's 2021 census for population and ward counts.

Every record is linked to the 753 units of the official register: OSM boundaries by area overlap (median intersection-over-union 0.99), census rows by district and name (751 exact, 2 by spelling), and Wikidata items by OSM tags and names within the same district (747 linked). Rule-based checks then produced 3,441 findings, each with a severity (error, out of date, gap, spelling variant), a cause, and a confidence level. Findings that rest on a fuzzy or cross-district match are marked for review; only the 3,166 high-confidence findings are used below. Group differences are tested with chi-square tests (permutation tests for small groups), with Holm correction for the 18 tests. No manual labelling was needed: the official sources provide the reference values, and the rules are covered by 91 unit tests.

**Checking the matching with machine learning.** Because every result depends on the Wikidata links, I re-did the matching as a classifier and measured it, again without hand labelling (weak supervision): the labels are the links that OSM mappers and Wikidata editors had recorded independently, for 108 local levels. A logistic regression on 21 name, district and type features, evaluated by cross-validation grouped by local level, ranked the right item first for 100% of them (95% lower bound 96.6%), against 95.4% for picking the most similar name. It accepts all 570 exact-name links made by the rules and disagrees with them on only 6 local levels. Five of those are two items for one palika. In the sixth, Bishrampur's OSM boundary carried a neighbouring palika's Nepali name, an error the rules had missed; it is now a rule of its own.

## Results

**RQ1 - each source fails differently.** Wikidata's problem is coverage and provenance: 80% of local levels have no population on Wikidata, and 90% have a district or population statement with no reference, or one that only says "imported from Wikipedia". Wikipedia's problem is age: 61% of articles carry superseded values, mostly 2011 census figures or province names from before 2018. OSM is the most complete source (all but 4 boundaries present) and contradicts the official register for only 8.8% of local levels. In total 101 local levels (13%) have at least one error and 496 (66%) at least one out-of-date value.

![Figure 1. Share of the 753 local levels with at least one high-confidence finding, by kind of problem and source.](paper/fig1_rq1.png)

*Figure 1. Share of the 753 local levels with at least one high-confidence finding, by kind of problem and source.*

**RQ2 - small places are missing, big places are wrong.** Rural municipalities are the least complete: 89% (95% CI 86%-92%) have no population on Wikidata, against 6% (95% CI 1%-27%) of the 17 cities. Cities in turn more often carry a Wikidata error or out-of-date value (65% (95% CI 41%-83%) against 9%). This is partly exposure: a value has to exist to be wrong. Wikipedia staleness depends on the province, from 45% in Gandaki to 75% in Koshi, and OSM problems concentrate in Lumbini (22%). Overall error rates do not differ by province once corrected for multiple testing.

![Figure 2. Problem rates by type of local level, with 95% Wilson intervals (17 cities, 276 municipalities, 460 rural municipalities).](paper/fig2_rq2_type.png)

*Figure 2. Problem rates by type of local level, with 95% Wilson intervals (17 cities, 276 municipalities, 460 rural municipalities).*

**RQ3 - most disagreement is out of date, not wrong.** Of 1,007 disagreements, 62% are superseded values, 28% are spelling or transliteration differences, and only 3% are plainly wrong. The wrong ones are few enough to fix by hand, which made the next step possible.

![Figure 3. Causes of the high-confidence disagreements (errors, out-of-date values and spelling variants), by source.](paper/fig3_rq3.png)

*Figure 3. Causes of the high-confidence disagreements (errors, out-of-date values and spelling variants), by source.*

## From audit to fixes

I turned the high-confidence errors into a fix plan and made 38 edits by hand, each logged with a link to the edit (10 cite the official register): 19 on Wikidata, 14 on OSM and 5 on Wikipedia. A script confirms each edit on the live sites and logs a link to it. Two findings came out of this step:

- **Vandalism.** The Wikidata item for Gaur municipality had been rewritten on 2 October 2026 as an Indian youth organisation: new label and description, country changed to India, district and coordinates removed. It stayed that way for two months until the audit's name check against the official register flagged it, and I restored it.
- **False duplicates.** What looked like duplicate items were mostly old village development committees (the units abolished in 2017) that had been given the new municipality's class. 84 items are affected. Merging them, the obvious fix, would have erased the old units, so I changed the matching rule and removed the wrong class instead.
After a full re-download and re-run, high-confidence errors fell from 111 to 81, and local levels with an error from 101 to 75. 10 planned fixes are left for review because they need local knowledge or a merge decision.

## Limits

The audit can only call a value wrong where an official reference exists (name, type, district, population, wards). A name that differs from the register may be a recent rename. Findings that depend on uncertain matches were excluded rather than verified. All sources change daily, so results describe one snapshot; a weekly scheduled job re-runs the whole audit to keep them current.

**Code, data and report:** https://github.com/madaneeyy/nepal-palika-data-audit (archived: doi:10.5281/zenodo.24943845). The linked dataset (753 local levels, all findings, per-column sources) is released under the Open Database License, with credit to OpenStreetMap contributors, Wikidata, the Survey Department of Nepal (via OCHA HDX), Nepal's National Statistics Office and Wikipedia contributors.

