"""Day 6 - check which planned fixes are live, and keep fixes/fixes_log.csv.

Read-only: fetches each target from the public APIs (Wikidata entity JSON, the OSM API,
the Wikipedia API) and evaluates the fix's `verify` clauses from fix_plan.csv:

  wd_current|P|Q        item has a current statement P = Q (not deprecated, no end time,
                        and best rank: preferred, or normal when nothing is preferred)
  wd_not_current|P|Q    no current statement P = Q
  wd_redirect           the item now redirects (merged)
  wd_label_not|text     English label differs from text
  wd_sitelink_not|title English Wikipedia sitelink differs from title
  osm_tag|k|v           relation has tag k=v
  osm_tag_not|k|v       relation does not have k=v
  wp_absent|n           article wikitext no longer contains the number n (with or without commas)
  manual                cannot be checked automatically; mark done by hand in fixes_log.csv

The log records the state of the source, not who edited it. When a fix is first seen in place
the latest revision (Wikidata, Wikipedia) or changeset (OSM) is recorded as its edit link.

Run:  python -m src.fixes.verify
"""

from datetime import UTC, datetime

import pandas as pd

from src.common import config as C
from src.common.http import PoliteSession
from src.fixes.plan import FIXES, PLAN

LOG = FIXES / "fixes_log.csv"
LOG_COLS = ["fix_id", "platform", "palika", "target", "status", "first_seen_done", "edit_url", "last_checked", "note"]


# ------------------------------------------------------------ pure checks (unit-tested)
def statement_value(claim: dict):
    v = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
    return v.get("id") if isinstance(v, dict) else v


def is_current(claims: list[dict], value: str) -> bool:
    """True if some statement with this value is current: not deprecated, no end time (P582),
    and of the best rank present for the property."""
    live = [c for c in claims if c.get("rank") != "deprecated" and "P582" not in c.get("qualifiers", {})]
    best = "preferred" if any(c.get("rank") == "preferred" for c in live) else "normal"
    return any(statement_value(c) == value and c.get("rank") == best for c in live)


def number_present(text: str, n: str) -> bool:
    n = str(int(float(n)))
    return n in text or f"{int(n):,}" in text


def wikidata_clause(entity: dict, kind: str, args: list[str]) -> bool:
    if kind == "wd_redirect":
        return entity["redirected"]
    if kind == "wd_label_not":
        return entity.get("labels", {}).get("en", {}).get("value") != args[0]
    if kind == "wd_sitelink_not":
        return entity.get("sitelinks", {}).get("enwiki", {}).get("title") != args[0]
    current = is_current(entity.get("claims", {}).get(args[0], []), args[1])
    return current if kind == "wd_current" else not current


# ------------------------------------------------------------------- fetchers
class Sources:
    def __init__(self):
        self.http = PoliteSession(min_interval=1.0, timeout=60)
        self.cache: dict[str, dict] = {}

    def wikidata(self, qid: str) -> dict:
        key = f"wd:{qid}"
        if key not in self.cache:
            data = self.http.get(f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json").json()["entities"]
            real = next(iter(data))
            self.cache[key] = {**data[real], "redirected": real != qid}
        return self.cache[key]

    def osm(self, rel: str) -> dict:
        key = f"osm:{rel}"
        if key not in self.cache:
            self.cache[key] = self.http.get(f"https://api.openstreetmap.org/api/0.6/relation/{rel}.json").json()[
                "elements"][0]
        return self.cache[key]

    def wikipedia(self, title: str) -> dict:
        key = f"wp:{title}"
        if key not in self.cache:
            r = self.http.get(C.WIKIPEDIA_API, params={
                "action": "query", "titles": title, "prop": "revisions", "rvprop": "ids|content",
                "rvslots": "main", "redirects": 1, "format": "json", "formatversion": 2}).json()
            rev = r["query"]["pages"][0]["revisions"][0]
            self.cache[key] = {"revid": rev["revid"], "text": rev["slots"]["main"]["content"]}
        return self.cache[key]


def evaluate(fix: pd.Series, src: Sources) -> tuple[str, str]:
    """-> (status, edit_url) with status done / pending / manual / error."""
    clauses = [c.split("|") for c in str(fix["verify"]).split(";") if c]
    if clauses == [["manual"]]:
        return "manual", ""
    try:
        if fix["platform"] == "wikidata":
            e = src.wikidata(fix["target"])
            ok = [wikidata_clause(e, kind, args) for kind, *args in clauses]
            url = f"https://www.wikidata.org/w/index.php?title={fix['target']}&oldid={e.get('lastrevid')}&diff=prev"
        elif fix["platform"] == "osm":
            el = src.osm(fix["target"].split("/")[1])
            tags = el.get("tags", {})
            ok = [(tags.get(k) == v) == (kind == "osm_tag") for kind, k, v in clauses]
            url = f"https://www.openstreetmap.org/changeset/{el.get('changeset')}"
        else:
            page = src.wikipedia(fix["target"])
            ok = [not number_present(page["text"], args[0]) for _, *args in clauses]
            url = f"https://en.wikipedia.org/w/index.php?oldid={page['revid']}&diff=prev"
    except Exception as ex:  # one unreachable target should not stop the rest
        return "error", f"{type(ex).__name__}: {ex}"
    return ("done" if all(ok) else "pending"), url


def main() -> None:
    plan = pd.read_csv(PLAN, dtype=str)
    old = pd.read_csv(LOG, dtype=str).set_index("fix_id") if LOG.exists() else pd.DataFrame(columns=LOG_COLS[1:])
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    src, rows = Sources(), []
    for _, fix in plan.iterrows():
        prev = old.loc[fix["fix_id"]] if fix["fix_id"] in old.index else pd.Series(dtype=str)
        status, url = evaluate(fix, src)
        row = {"fix_id": fix["fix_id"], "platform": fix["platform"], "palika": fix["palika"], "target": fix["target"],
               "status": status, "first_seen_done": prev.get("first_seen_done"), "edit_url": prev.get("edit_url"),
               "last_checked": now, "note": prev.get("note")}
        if status == "manual" and str(prev.get("status")).startswith("done"):
            row["status"] = prev["status"]  # marked done by hand
        elif status == "done" and not isinstance(prev.get("first_seen_done"), str):
            row["first_seen_done"], row["edit_url"] = now, url
        elif status == "error":
            row["note"] = url
        rows.append(row)
    log = pd.DataFrame(rows, columns=LOG_COLS)
    FIXES.mkdir(exist_ok=True)
    log.to_csv(LOG, index=False, encoding="utf-8")
    summary = log.merge(plan[["fix_id", "tier"]], on="fix_id").groupby(["tier", "platform", "status"]).size()
    print(f"wrote {LOG}\n{summary.to_string()}")


if __name__ == "__main__":
    main()
