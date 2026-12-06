# Day 1 data summary (2026-12-06)

| Source | Measure | Count | Expected |
|---|---|---:|---:|
| Wikidata | items typed as a local level (not dissolved) | 784 | 753 |
| Wikidata | ... with English Wikipedia link | 754 |  |
| Wikidata | ... with a district link | 735 |  |
| Wikidata | ... with a population value | 90 |  |
| Wikidata | ... with an OSM relation ID | 49 |  |
| OSM | provinces (level 4) | 7 | 7 |
| OSM | districts (level 6) | 77 | 77 |
| OSM | local levels (level 7) | 749 | 753 |
| OSM | ... with a wikidata tag | 121 |  |
| OSM | ... with a name:en tag | 417 |  |
| OSM | wards (level 9) | 6741 | 6743 |
| Wikipedia | articles downloaded | 756 |  |
| Wikipedia | ... with an infobox | 724 |  |
| Wikipedia | ... with infobox population_total | 702 |  |

## Wikidata local-level types (not dissolved)

| Type | Count | Expected |
|---|---:|---:|
| rural_municipality | 483 | 460 |
| municipality | 283 | 276 |
| sub_metropolitan_city | 10 | 11 |
| metropolitan_city | 6 | 6 |
| municipality|rural_municipality | 1 |  |
| municipality|sub_metropolitan_city | 1 |  |

## Issues for Day 2

- Wikidata has 784 current local-level items for 753 real ones: find duplicates and pre-2017 entities (items without an English Wikipedia link are the first suspects).
- Items with more than one type, and items with no district link, need checking.
- OSM has fewer local levels and wards than expected: list which ones are missing.
- Few OSM boundaries carry a wikidata tag, so OSM ↔ Wikidata matching must use names (name:en / name, plus district containment) for most local levels.
- Wikipedia infobox populations far exceed Wikidata's: parse `population_total` and `population_as_of`, and keep only 2021 census values as gold answers.
