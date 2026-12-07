# How reliable is open data on Nepal's 753 local governments?

*A cross-source audit of Wikidata, OpenStreetMap and Wikipedia against the official register (Survey Department, via HDX COD-AB) and the 2021 census (National Statistics Office).*

Generated automatically by `python -m src.analysis.report` on 2026-12-07 12:50 UTC. Every number below is recomputed from the data on each run. Only **high-confidence** findings are counted; findings that depend on a fuzzy or cross-district match are kept in `data/clean/findings.csv` as `needs_review` and left out.

## Key numbers

- Local levels audited: **753** (official register; protected areas excluded).
- With at least one **error** in some source: **77** (10%).
- With at least one **out-of-date** value: **500** (66%).
- Wikidata has no population for **81%** of local levels, and **90%** have a district or population statement with no reference, or one that only says "imported from Wikipedia".
- Wikipedia is out of date for **61%** of local levels (mostly 2011 census figures, or pre-2018 province names).
- OpenStreetMap contradicts the official references for **7.3%**.
- Of 990 disagreements, **63%** are out-of-date values, **29%** are spelling or naming differences, and **2%** are plainly wrong.

## RQ1. How common is each kind of problem, per source?

![RQ1](figures/rq1_problems.png)

Problem kinds: *missing* (no value, item or boundary), *duplicated* (two items for one local level), *outdated* (a superseded value such as a 2011 population or an old province name), *contradictory* (differs from the official register or census), *untraceable* (no reference, or only "imported from Wikipedia").

| kind | source | findings | palikas | share |
|---|---|---|---|---|
| missing | Wikidata | 658 | 650 | 86.3% |
| missing | Wikipedia | 116 | 109 | 14.5% |
| missing | OpenStreetMap | 4 | 4 | 0.5% |
| duplicated | Wikidata | 3 | 3 | 0.4% |
| outdated | Wikidata | 73 | 73 | 9.7% |
| outdated | Wikipedia | 548 | 461 | 61.2% |
| contradictory | Wikidata | 20 | 20 | 2.7% |
| contradictory | Wikipedia | 29 | 29 | 3.9% |
| contradictory | OpenStreetMap | 57 | 55 | 7.3% |
| untraceable | Wikidata | 737 | 677 | 89.9% |

Wikidata's main weakness is coverage and provenance rather than wrong values: most items have no population, and most district statements were bot-imported from Wikipedia without a primary source. Wikipedia's main weakness is age. OpenStreetMap is the most complete source and rarely contradicts the official register.

## RQ2. Do problem rates differ by province, type and size?

![RQ2 by province](figures/rq2_province.png)

![RQ2 by type](figures/rq2_type.png)

![RQ2 by size](figures/rq2_size.png)

Rates are the share of local levels with the outcome, with a 95% Wilson interval. Each factor is tested with a chi-square test of independence; where an expected cell count is below 5 (for example the 17 cities), a permutation p-value (10,000 shuffles) is used instead. p-values are Holm-adjusted across all 18 tests. Size is the 2021 census population, split into thirds.

| factor | outcome | Cramér's V | test | p | p (Holm) | significant |
|---|---|---|---|---|---|---|
| province | at least one error | 0.135 | chi-square | 0.034 | 0.237 | no |
| province | at least one out-of-date value | 0.241 | chi-square | <0.001 | <0.001 | yes |
| province | Wikidata error or out-of-date value | 0.102 | chi-square | 0.246 | 0.921 | no |
| province | Wikipedia error or out-of-date value | 0.241 | chi-square | <0.001 | <0.001 | yes |
| province | OSM error or gap (excluding missing wikidata= tags) | 0.225 | chi-square | <0.001 | <0.001 | yes |
| province | no population on Wikidata | 0.13 | chi-square | 0.048 | 0.285 | no |
| type | at least one error | 0.126 | permutation | 0.007 | 0.055 | no |
| type | at least one out-of-date value | 0.067 | chi-square | 0.184 | 0.921 | no |
| type | Wikidata error or out-of-date value | 0.29 | permutation | <0.001 | 0.001 | yes |
| type | Wikipedia error or out-of-date value | 0.139 | chi-square | <0.001 | 0.007 | yes |
| type | OSM error or gap (excluding missing wikidata= tags) | 0.021 | permutation | 0.878 | 0.987 | no |
| type | no population on Wikidata | 0.39 | permutation | <0.001 | 0.001 | yes |
| size | at least one error | 0.065 | chi-square | 0.207 | 0.921 | no |
| size | at least one out-of-date value | 0.141 | chi-square | <0.001 | 0.005 | yes |
| size | Wikidata error or out-of-date value | 0.186 | chi-square | <0.001 | <0.001 | yes |
| size | Wikipedia error or out-of-date value | 0.195 | chi-square | <0.001 | <0.001 | yes |
| size | OSM error or gap (excluding missing wikidata= tags) | 0.043 | chi-square | 0.493 | 0.987 | no |
| size | no population on Wikidata | 0.244 | chi-square | <0.001 | <0.001 | yes |

What the tests say:

- **Province.** Wikipedia staleness ranges from 46% (36%-56%) in Gandaki to 75% (67%-82%) in Koshi: some provinces' articles have been updated with 2021 census figures, others not. OSM problems concentrate in Lumbini (22% (15%-31%), against 3% (1%-8%) in Bagamati). Overall error rates by province do not differ significantly after correction.
- **Type.** Rural municipalities are the least complete: 91% (88%-93%) have no population on Wikidata, against 6% (1%-27%) of cities. Cities, in turn, more often carry a Wikidata error or out-of-date value (65% (41%-83%) against 7% (5%-10%)) and have more errors overall (35% (17%-59%) against 10% (7%-13%)).
- **Size.** By population third (small / middle / large), Wikidata population is missing for 90% / 84% / 68%, Wikidata errors or out-of-date values affect 8% / 8% / 22%, and Wikipedia errors or out-of-date values affect 66% / 75% / 52%. Larger places have more Wikidata statements, and so more that can go out of date; their Wikipedia articles, by contrast, are less often out of date.

**Caveat (exposure).** A value can only be wrong or out of date if it exists. Cities have more statements and longer articles, so higher error rates there partly reflect more exposure, not worse editing. The rates are per local level, not per statement. Intervals for cities are wide (n=17).

## RQ3. Why do the sources disagree?

![RQ3](figures/rq3_causes.png)

| source | outdated | naming | wrong | duplicate | unclear | total |
|---|---|---|---|---|---|---|
| OpenStreetMap | 0 | 119 | 13 | 0 | 14 | 146 |
| Wikidata | 73 | 89 | 1 | 3 | 19 | 185 |
| Wikipedia | 548 | 82 | 2 | 0 | 27 | 659 |

Causes: *outdated* (a superseded value), *naming* (the same place spelled differently, e.g. transliteration), *wrong* (contradicts the official reference with no innocent explanation), *duplicate* (two Wikidata items), *unclear* (the rule cannot tell which applies).

Most disagreement is benign in origin: out-of-date census figures and transliteration variants. The plainly wrong values are few, which makes them practical to fix by hand (Day 6).

### Examples of high-confidence errors

| check | source | palika | district_name | value | expected |
|---|---|---|---|---|---|
| vdc_item_with_palika_class | wikidata | Ajayameru | Dadeldhura | Q3427639 | palika item is Q98768998 |
| duplicate_item | wikidata | Chauri Deurali | Kavrepalanchok | Q104879002 | merge with Q30301503 |
| osm_wrong_wikidata_tag | osm | Nagarain | Dhanusha | Q6958552 |  |
| osm_name_ne_of_other_palika | osm | Mahalaxmi | Lalitpur | ललितपुर महानगरपालिका | महालक्ष्मी नगरपालिका |
| type_conflict | osm | Marma | Darchula District (Nepal) | municipality | rural_municipality |
| ward_count_differs_from_official | wikipedia | Manebhanjyang | Okhaldhunga | 10 | 9 |
| ward_count_differs_from_official | osm | Gulariya | Bardiya | 13 | 12 |
| population_differs_from_census | wikipedia | Pokhara | Kaski | 600051 | 513504 |
| population_differs_from_census | wikidata | Nijagadh | Bara | 36591 | 37687 |
| wikipedia_link_to_other_topic | wikidata | Kanchanrup | Saptari | Kanchanrup | palika article |

## Method notes and limits

- The backbone is the official register (HDX COD-AB level 3; 775 units = 753 local levels + 22 protected areas). Records are linked by OSM `wikidata=` tags, then by name within the same district, then fuzzily; boundaries are linked to the register by area overlap (IoU >= 0.5).
- Census figures come from the NSO 2021 results portal and are linked to the register by district and name (751 exact, 2 by similarity; type agrees for all 753).
- A difference from the official register is called an error only where the reference covers the field (name, type, district, population, ward count). Name differences may be recent official renames not yet in the register.
- No manual labelling was done; rules are tested on synthetic cases (`tests/`).

Sources: Wikidata (CC0), OpenStreetMap contributors (ODbL), Wikipedia (CC BY-SA), Survey Department of Nepal via OCHA HDX (CC BY-IGO), National Statistics Office of Nepal, National Population and Housing Census 2021.
