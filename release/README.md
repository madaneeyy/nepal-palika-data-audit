# Nepal local levels: linked open data and quality findings

Version 2026.12.06. One row per official local level (palika) of Nepal (753), linked across
OpenStreetMap, Wikidata and English Wikipedia, with the official register (Survey Department) and
the 2021 census (National Statistics Office); plus 3,400 data-quality findings
(3,163 high confidence) from the audit in this repository.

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
