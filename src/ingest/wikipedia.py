"""Day 1 - download English Wikipedia articles for every local level found in Wikidata.

Titles come from the Wikidata sitelinks (data/raw/wikidata/palikas_wikidata.csv), so no
name matching is needed here. Articles are fetched 50 per request via the MediaWiki API.

Outputs (data/raw/wikipedia/):
  pages.jsonl   one line per article: qid, requested title, final title, pageid,
                length (bytes, used later as a "how documented is it" signal),
                last edit timestamp, and the full wikitext (infoboxes parsed on Day 2)

Wikipedia text is CC BY-SA 4.0.

Run:  python -m src.ingest.wikipedia
"""

import pandas as pd

from src.common import config as C
from src.common.http import PoliteSession
from src.common.io import write_jsonl

BATCH = 50  # MediaWiki limit for page content per request (non-bot clients)


def batched(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def fetch_batch(session: PoliteSession, titles: list[str]) -> list[dict]:
    resp = session.get(
        C.WIKIPEDIA_API,
        params={
            "action": "query",
            "titles": "|".join(titles),
            "prop": "revisions|info",
            "rvprop": "content|timestamp",
            "rvslots": "main",
            "redirects": 1,
            "format": "json",
            "formatversion": 2,
            "maxlag": 5,
        },
    )
    data = resp.json()
    if "error" in data:
        raise RuntimeError(data["error"])
    query = data["query"]

    # Map final titles back to the titles we asked for (normalisation + redirects).
    final_of = {t: t for t in titles}
    for step in ("normalized", "redirects"):
        for m in query.get(step, []):
            for k, v in final_of.items():
                if v == m["from"]:
                    final_of[k] = m["to"]
    requested_of = {v: k for k, v in final_of.items()}

    rows = []
    for page in query["pages"]:
        rev = (page.get("revisions") or [{}])[0]
        rows.append(
            {
                "requested_title": requested_of.get(page["title"], page["title"]),
                "title": page["title"],
                "pageid": page.get("pageid"),
                "missing": page.get("missing", False),
                "length": page.get("length"),
                "last_edit": rev.get("timestamp"),
                "wikitext": rev.get("slots", {}).get("main", {}).get("content"),
            }
        )
    return rows


def main() -> None:
    palikas = pd.read_csv(C.RAW_WIKIDATA / "palikas_wikidata.csv", encoding="utf-8")
    palikas = palikas[palikas["enwiki_title"].notna()]
    qid_of = dict(zip(palikas["enwiki_title"], palikas["qid"], strict=True))
    titles = sorted(qid_of)
    print(f"Fetching {len(titles)} English Wikipedia articles in batches of {BATCH} ...")

    session = PoliteSession(min_interval=1.0)
    rows = []
    for i, batch in enumerate(batched(titles, BATCH), 1):
        rows.extend(fetch_batch(session, batch))
        print(f"  batch {i}: {len(rows)} pages so far")

    for r in rows:
        r["qid"] = qid_of.get(r["requested_title"])
    n = write_jsonl(C.RAW_WIKIPEDIA / "pages.jsonl", rows)

    df = pd.DataFrame(rows)
    has_text = df["wikitext"].notna()
    has_infobox = df["wikitext"].fillna("").str.contains(r"\{\{\s*Infobox", case=False)
    has_pop = df["wikitext"].fillna("").str.contains(r"population_total\s*=\s*\d", case=False)
    print("\nWikipedia summary")
    print(f"  pages saved:              {n}")
    print(f"  missing pages:            {int(df['missing'].sum())}")
    print(f"  with wikitext:            {int(has_text.sum())}")
    print(f"  with an infobox:          {int(has_infobox.sum())}")
    print(f"  infobox population_total: {int(has_pop.sum())}")
    print(f"  median article length:    {int(df['length'].median())} bytes")


if __name__ == "__main__":
    main()
