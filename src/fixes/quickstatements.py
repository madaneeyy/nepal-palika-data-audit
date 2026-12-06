"""Day 6 - write the tier-1 Wikidata fixes as a QuickStatements (v1) batch.

The batch is pasted into https://quickstatements.toolforge.org/ by a person, logged in with
their own account, who reviews it before running. Nothing is sent from here.

Fixes already marked done in fixes_log.csv are left out (run verify first).

Covers: districts split in 2017 (add new district with reference + end time on the old one),
wrong district (remove + add), type with an ended class (end time + reference), dissolved item
with a current class (remove). Not covered: Gaur (a revert, done from the item history), ranks
(QuickStatements cannot set them; the end time is enough), tier 2.

Output: fixes/quickstatements_tier1.txt
Run:    python -m src.fixes.quickstatements
"""

from datetime import date

import pandas as pd

from src.fixes.plan import FIXES, HDX_REF, PLAN
from src.fixes.verify import LOG

END_2017 = "+2017-00-00T00:00:00Z/9"  # year precision


def reference(today: str) -> str:
    return f'|S854|"{HDX_REF}"|S813|+{today}T00:00:00Z/11'


def lines_for(fix: pd.Series, check: str, today: str) -> list[str]:
    q = fix["target"]
    old = [c.split("|") for c in fix["verify"].split(";") if c.startswith("wd_not_current")]
    new = [c.split("|") for c in fix["verify"].split(";") if c.startswith("wd_current")]
    note = f"/* {fix['fix_id']}: per official register (Survey Department of Nepal, COD-AB) */"
    out = []
    if check in ("district_pre2017", "type_conflict"):
        for _, prop, value in new:
            out.append(f"{q}|{prop}|{value}{reference(today)} {note}")
        for _, prop, value in old:
            out.append(f"{q}|{prop}|{value}|P582|{END_2017} {note}")
    elif check == "district_conflict":
        for _, prop, value in old:
            out.append(f"-{q}|{prop}|{value} {note}")
        for _, prop, value in new:
            out.append(f"{q}|{prop}|{value}{reference(today)} {note}")
    elif check == "dissolved_but_current_class":
        for _, prop, value in old:
            out.append(f"-{q}|{prop}|{value} /* {fix['fix_id']}: dissolved pre-2017 unit; the palika has its own item */")
    return out


def main() -> None:
    plan = pd.read_csv(PLAN, dtype=str).fillna("")
    checks = pd.read_csv(FIXES / "findings_before.csv", dtype=str).set_index("finding_id")["check"]
    done = set(pd.read_csv(LOG, dtype=str).query("status == 'done'")["fix_id"]) if LOG.exists() else set()
    today = date.today().isoformat()
    lines, skipped = [], []
    todo = plan[(plan["tier"] == "1") & (plan["platform"] == "wikidata") & ~plan["fix_id"].isin(done)]
    print("already done (run verify first to refresh):", sorted(done & set(plan["fix_id"])))
    for _, fix in todo.iterrows():
        got = lines_for(fix, checks.get(fix["finding_id"], ""), today)
        (lines.extend(got) if got else skipped.append(f"{fix['fix_id']} {fix['palika']}"))
    path = FIXES / "quickstatements_tier1.txt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {path}: {len(lines)} commands")
    print("not in the batch (do by hand):", skipped)


if __name__ == "__main__":
    main()
