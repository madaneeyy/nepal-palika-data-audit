"""Run the whole audit: (download) -> parse -> link -> checks -> statistics, figures, report -> release.

Usage:
  python run_audit.py              re-run on the data already in data/raw/
  python run_audit.py --download   fetch fresh data first (what the weekly CI job does)

A failed download is a warning, not a stop: the run continues with the copy already in
data/raw/ (the weekly job restores it from a cache). If that copy is missing too, the parse
step that needs it fails and the run stops there.
"""

import inspect
import sys

import run_day1
import run_day2
from src.analysis import report
from src.checks import run as checks
from src.match import link
from src.release import build as release


def main() -> None:
    download = run_day1.STEPS if "--download" in sys.argv else ()
    failed = []
    for step in download:
        print(f"\n=== {step.__name__} ===")
        try:
            # steps that cache their downloads (OSM) must re-fetch, or edits never show up
            fresh = {"refresh": True} if "refresh" in inspect.signature(step.main).parameters else {}
            step.main(**fresh)
        except Exception as e:  # network or source outage: keep the previous raw data
            failed.append(step.__name__)
            print(f"::warning::download {step.__name__} failed ({type(e).__name__}: {e}); using cached raw data")
    for step in run_day2.STEPS + (link, checks, report, release):
        print(f"\n=== {step.__name__} ===")
        step.main()
    if failed:
        print(f"\nfinished with stale sources: {', '.join(failed)}")


if __name__ == "__main__":
    main()
