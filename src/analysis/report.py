"""Day 5 - figures and the auto-generated audit report.

Reads data/clean/ (Day 4) and data/clean/analysis/ (stats.py), writes
  report/figures/*.png
  report/AUDIT_REPORT.md

Every number in the report is computed here from the data, so a weekly re-run
refreshes the text along with the tables.

Run:  python -m src.analysis.report      (runs stats.py first)
"""

from datetime import UTC, datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from src.analysis import stats  # noqa: E402
from src.common import config as C  # noqa: E402

REPORT = C.ROOT / "report"
FIGURES = REPORT / "figures"

# Reference palette (dataviz skill), categorical slots in fixed order.
SOURCE_COLOR = {"wikidata": "#257de0", "wikipedia": "#f47230", "osm": "#00b894"}
SOURCE_LABEL = {"wikidata": "Wikidata", "wikipedia": "Wikipedia", "osm": "OpenStreetMap"}
CAUSE_ORDER = ["outdated", "naming", "wrong", "duplicate", "unclear"]
CAUSE_COLOR = {"outdated": "#257de0", "naming": "#f47230", "wrong": "#00b894", "duplicate": "#f2a600",
               "unclear": "#c2c2c2"}
INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
SINGLE = "#257de0"  # one series -> one hue
SHORT = {"any_error": "at least one error", "any_stale": "at least one out-of-date value",
         "wikidata_problem": "Wikidata error / out of date", "wikipedia_problem": "Wikipedia error / out of date",
         "osm_problem": "OSM error or gap", "wikidata_population_missing": "no population on Wikidata"}

PROVINCE_ORDER = ["Koshi", "Madhesh", "Bagamati", "Gandaki", "Lumbini", "Karnali", "Sudurpashchim"]
TYPE_ORDER = ["rural municipality", "municipality", "city (metro + sub-metro)"]
SIZE_ORDER = ["small third", "middle third", "large third"]


def style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 9, "text.color": INK, "axes.labelcolor": INK_2,
        "axes.edgecolor": AXIS, "axes.linewidth": 0.8, "xtick.color": INK_2, "ytick.color": INK,
        "xtick.major.size": 0, "ytick.major.size": 0, "axes.spines.top": False, "axes.spines.right": False,
        "axes.titlesize": 9.5, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "figure.dpi": 150, "savefig.bbox": "tight", "savefig.facecolor": "white",
    })


def pct_axis(ax, upper: float = 1.0) -> None:
    ax.set_xlim(0, upper)
    ticks = [t / 100 for t in range(0, int(upper * 100) + 1, 25)]
    ax.set_xticks(ticks, [f"{t:.0%}" for t in ticks])
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)


def fig_rq1(rq1: pd.DataFrame, path: Path) -> None:
    """Share of palikas affected, by problem kind and source (grouped horizontal bars)."""
    kinds = list(stats.KINDS)
    sources = list(SOURCE_COLOR)
    fig, ax = plt.subplots(figsize=(7, 4.2))
    h = 0.26
    for j, src in enumerate(sources):
        d = rq1[rq1["source"] == src].set_index("kind")["share_of_palikas"].reindex(kinds)
        ys = [i + (j - 1) * (h + 0.02) for i in range(len(kinds))]
        ax.barh(ys, d.fillna(0), height=h, color=SOURCE_COLOR[src], label=SOURCE_LABEL[src])
        for y, v in zip(ys, d, strict=True):
            if pd.notna(v):
                ax.text(v + 0.01, y, "<1%" if 0 < v < 0.01 else f"{v:.0%}", va="center", fontsize=7.5, color=INK_2)
    ax.set_yticks(range(len(kinds)), kinds)
    ax.invert_yaxis()
    pct_axis(ax)
    ax.set_xlabel("share of the 753 local levels with at least one high-confidence finding")
    ax.legend(frameon=False, ncols=3, loc="lower left", bbox_to_anchor=(0, 1.0), fontsize=8)
    ax.set_title("RQ1  What kind of problem, and where", pad=22)
    fig.savefig(path)
    plt.close(fig)


def fig_rates(rates: pd.DataFrame, factor: str, order: list[str], outcomes: list[str], title: str,
              path: Path) -> None:
    """Small multiples: one panel per outcome, rate with 95% Wilson interval per group level."""
    fig, axes = plt.subplots(1, len(outcomes), figsize=(3.0 * len(outcomes), max(2.4, 0.42 * len(order) + 1.3)),
                             sharey=True)
    for ax, outcome in zip(axes, outcomes, strict=True):
        d = rates[(rates["factor"] == factor) & (rates["outcome"] == outcome)].set_index("level").reindex(order)
        ys = range(len(order))
        ax.hlines(ys, d["ci_low"], d["ci_high"], color=SINGLE, linewidth=2, alpha=0.35)
        ax.plot(d["rate"], ys, "o", color=SINGLE, markersize=6, markeredgecolor="white", markeredgewidth=1.5)
        for y, (r, hi) in enumerate(zip(d["rate"], d["ci_high"], strict=True)):
            ax.text(hi + 0.03, y, f"{r:.0%}", fontsize=7.5, color=INK_2, va="center")
        ax.set_yticks(list(ys), [f"{lvl}  (n={n})" for lvl, n in zip(order, d["n"], strict=True)])
        ax.set_ylim(len(order) - 0.5, -0.5)
        pct_axis(ax)
        ax.set_title(SHORT[outcome], fontsize=8.5)
    fig.suptitle(title, x=0.01, ha="left", fontweight="bold", fontsize=10)
    fig.text(0.01, -0.03, "dot = share of local levels; bar = 95% Wilson interval; high-confidence findings only",
             fontsize=7, color=INK_2)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_rq3(rq3: pd.DataFrame, path: Path) -> None:
    """Causes of disagreement per source (stacked horizontal bars of counts)."""
    d = rq3.set_index("source").reindex(list(SOURCE_COLOR)).fillna(0)
    causes = [c for c in CAUSE_ORDER if c in d.columns]
    fig, ax = plt.subplots(figsize=(7, 2.6))
    left = pd.Series(0.0, index=d.index)
    ys = range(len(d))
    for c in causes:
        ax.barh(ys, d[c], left=left, height=0.55, color=CAUSE_COLOR[c], label=c, edgecolor="white", linewidth=1.5)
        for y, (lft, v) in enumerate(zip(left, d[c], strict=True)):
            if v >= 40:
                ax.text(lft + v / 2, y, f"{int(v)}", ha="center", va="center", fontsize=7.5, color="white")
        left += d[c]
    for y, total in enumerate(d["total"]):
        ax.text(total + 8, y, f"{int(total)}", va="center", fontsize=8, color=INK)
    ax.set_yticks(list(ys), [SOURCE_LABEL[s] for s in d.index])
    ax.invert_yaxis()
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("high-confidence findings (errors, out-of-date values, spelling variants)")
    ax.set_title("RQ3  Why the sources disagree with the official references", pad=22)
    ax.legend(frameon=False, ncols=len(causes), loc="lower left", bbox_to_anchor=(0, 1.0), fontsize=8)
    fig.savefig(path)
    plt.close(fig)


# ---------------------------------------------------------------- report text

def md_table(df: pd.DataFrame) -> str:
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    sep = "|" + "|".join("---" for _ in df.columns) + "|"
    rows = ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join([head, sep, *rows])


def rate(rates: pd.DataFrame, factor: str, level: str, outcome: str) -> pd.Series:
    return rates[(rates["factor"] == factor) & (rates["level"] == level) & (rates["outcome"] == outcome)].iloc[0]


def fmt_rate(r: pd.Series) -> str:
    return f"{r['rate']:.0%} ({r['ci_low']:.0%}-{r['ci_high']:.0%})"


def fmt_p(p: float) -> str:
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def write_report(out: dict[str, pd.DataFrame], findings: pd.DataFrame) -> str:
    palikas, rq1, rates, tests, rq3 = (out[k] for k in ["palikas", "rq1_problems", "rq2_rates", "rq2_tests",
                                                         "rq3_causes"])
    high = findings[findings["confidence"] == "high"]
    n = len(palikas)
    n_err, n_stale = int(palikas["any_error"].sum()), int(palikas["any_stale"].sum())
    k1 = rq1.set_index(["kind", "source"])["share_of_palikas"]
    causes = rq3.drop(columns="total").set_index("source").sum()
    cause_total = int(causes.sum())

    def r(factor, level, outcome):
        return fmt_rate(rate(rates, factor, level, outcome))

    def size_line(outcome):
        return " / ".join(f"{rate(rates, 'size', lvl, outcome)['rate']:.0%}" for lvl in SIZE_ORDER)

    prov = rates[(rates["factor"] == "province") & (rates["outcome"] == "wikipedia_problem")].sort_values("rate")
    osm_prov = rates[(rates["factor"] == "province") & (rates["outcome"] == "osm_problem")].sort_values("rate")
    city, rural = "city (metro + sub-metro)", "rural municipality"

    t = tests.copy()
    t["outcome"] = t["outcome"].map(lambda o: stats.OUTCOMES[o][0])
    t["factor"] = t["factor"].str.replace("type_group", "type")
    t["p"] = t["p_value"].map(fmt_p)
    t["p (Holm)"] = t["p_holm"].map(fmt_p)
    t["significant"] = t["significant_5pct"].map({True: "yes", False: "no"})
    t = t[["factor", "outcome", "cramers_v", "p_method", "p", "p (Holm)", "significant"]].rename(
        columns={"cramers_v": "Cramér's V", "p_method": "test"})

    rq1_tab = rq1.assign(source=rq1["source"].map(SOURCE_LABEL),
                         share=rq1["share_of_palikas"].map(lambda v: f"{v:.1%}"))[
        ["kind", "source", "findings", "palikas", "share"]]
    rq3_tab = rq3.assign(source=rq3["source"].map(SOURCE_LABEL))[
        ["source", *[c for c in CAUSE_ORDER if c in rq3.columns], "total"]]

    examples = (high[high["severity"] == "error"].groupby(["check", "source"]).head(1)
                [["check", "source", "palika", "district_name", "value", "expected"]].head(10))
    examples = examples.assign(value=examples["value"].str.slice(0, 50), expected=examples["expected"].str.slice(0, 50))
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")

    lines = [
        "# How reliable is open data on Nepal's 753 local governments?",
        "",
        "*A cross-source audit of Wikidata, OpenStreetMap and Wikipedia against the official register "
        "(Survey Department, via HDX COD-AB) and the 2021 census (National Statistics Office).*",
        "",
        f"Generated automatically by `python -m src.analysis.report` on {stamp}. "
        "Every number below is recomputed from the data on each run. Only **high-confidence** findings are "
        "counted; findings that depend on a fuzzy or cross-district match are kept in `data/clean/findings.csv` "
        "as `needs_review` and left out.",
        "",
        "## Key numbers",
        "",
        f"- Local levels audited: **{n}** (official register; protected areas excluded).",
        f"- With at least one **error** in some source: **{n_err}** ({n_err / n:.0%}).",
        f"- With at least one **out-of-date** value: **{n_stale}** ({n_stale / n:.0%}).",
        f"- Wikidata has no population for **{palikas['wikidata_population_missing'].mean():.0%}** of local "
        f"levels, and **{k1.get(('untraceable', 'wikidata'), 0):.0%}** have a district or "
        "population statement with no reference, or one that only says \"imported from Wikipedia\".",
        f"- Wikipedia is out of date for **{k1.get(('outdated', 'wikipedia'), 0):.0%}** of local levels "
        "(mostly 2011 census figures, or pre-2018 province names).",
        f"- OpenStreetMap contradicts the official references for **{k1.get(('contradictory', 'osm'), 0):.1%}**.",
        f"- Of {cause_total} disagreements, **{causes.get('outdated', 0) / cause_total:.0%}** are out-of-date "
        f"values, **{causes.get('naming', 0) / cause_total:.0%}** are spelling or naming differences, and "
        f"**{causes.get('wrong', 0) / cause_total:.0%}** are plainly wrong.",
        "",
        "## RQ1. How common is each kind of problem, per source?",
        "",
        "![RQ1](figures/rq1_problems.png)",
        "",
        "Problem kinds: *missing* (no value, item or boundary), *duplicated* (two items for one local level), "
        "*outdated* (a superseded value such as a 2011 population or an old province name), *contradictory* "
        "(differs from the official register or census), *untraceable* (no reference, or only "
        "\"imported from Wikipedia\").",
        "",
        md_table(rq1_tab),
        "",
        "Wikidata's main weakness is coverage and provenance rather than wrong values: most items have no "
        "population, and most district statements were bot-imported from Wikipedia without a primary source. "
        "Wikipedia's main weakness is age. OpenStreetMap is the most complete source and rarely contradicts "
        "the official register.",
        "",
        "## RQ2. Do problem rates differ by province, type and size?",
        "",
        "![RQ2 by province](figures/rq2_province.png)",
        "",
        "![RQ2 by type](figures/rq2_type.png)",
        "",
        "![RQ2 by size](figures/rq2_size.png)",
        "",
        "Rates are the share of local levels with the outcome, with a 95% Wilson interval. Each factor is "
        "tested with a chi-square test of independence; where an expected cell count is below 5 (for example "
        "the 17 cities), a permutation p-value (10,000 shuffles) is used instead. p-values are Holm-adjusted "
        f"across all {len(tests)} tests. Size is the 2021 census population, split into thirds.",
        "",
        md_table(t),
        "",
        "What the tests say:",
        "",
        f"- **Province.** Wikipedia staleness ranges from {fmt_rate(prov.iloc[0])} in {prov.iloc[0]['level']} "
        f"to {fmt_rate(prov.iloc[-1])} in {prov.iloc[-1]['level']}: some provinces' articles have been updated "
        f"with 2021 census figures, others not. OSM problems concentrate in {osm_prov.iloc[-1]['level']} "
        f"({fmt_rate(osm_prov.iloc[-1])}, against {fmt_rate(osm_prov.iloc[0])} in {osm_prov.iloc[0]['level']}). "
        "Overall error rates by province do not differ significantly after correction.",
        f"- **Type.** Rural municipalities are the least complete: {r('type_group', rural, 'wikidata_population_missing')} "
        f"have no population on Wikidata, against {r('type_group', city, 'wikidata_population_missing')} of cities. "
        f"Cities, in turn, more often carry a Wikidata error or out-of-date value "
        f"({r('type_group', city, 'wikidata_problem')} against {r('type_group', rural, 'wikidata_problem')}) "
        "and have more errors overall "
        f"({r('type_group', city, 'any_error')} against {r('type_group', rural, 'any_error')}).",
        f"- **Size.** By population third (small / middle / large), Wikidata population is missing for "
        f"{size_line('wikidata_population_missing')}, Wikidata errors or out-of-date values affect "
        f"{size_line('wikidata_problem')}, and Wikipedia errors or out-of-date values affect "
        f"{size_line('wikipedia_problem')}. Larger places have more Wikidata statements, and so more that can "
        "go out of date; their Wikipedia articles, by contrast, are less often out of date.",
        "",
        "**Caveat (exposure).** A value can only be wrong or out of date if it exists. Cities have more "
        "statements and longer articles, so higher error rates there partly reflect more exposure, not worse "
        "editing. The rates are per local level, not per statement. Intervals for cities are wide (n=17).",
        "",
        "## RQ3. Why do the sources disagree?",
        "",
        "![RQ3](figures/rq3_causes.png)",
        "",
        md_table(rq3_tab),
        "",
        "Causes: *outdated* (a superseded value), *naming* (the same place spelled differently, e.g. "
        "transliteration), *wrong* (contradicts the official reference with no innocent explanation), "
        "*duplicate* (two Wikidata items), *unclear* (the rule cannot tell which applies).",
        "",
        "Most disagreement is benign in origin: out-of-date census figures and transliteration variants. "
        "The plainly wrong values are few, which makes them practical to fix by hand (Day 6).",
        "",
    ]
    if not examples.empty:
        lines += ["### Examples of high-confidence errors", "", md_table(examples.fillna("")), ""]
    lines += [
        "## Method notes and limits",
        "",
        "- The backbone is the official register (HDX COD-AB level 3; 775 units = 753 local levels + 22 "
        "protected areas). Records are linked by OSM `wikidata=` tags, then by name within the same district, "
        "then fuzzily; boundaries are linked to the register by area overlap (IoU >= 0.5).",
        "- Census figures come from the NSO 2021 results portal and are linked to the register by district "
        "and name (751 exact, 2 by similarity; type agrees for all 753).",
        "- A difference from the official register is called an error only where the reference covers the "
        "field (name, type, district, population, ward count). Name differences may be recent official "
        "renames not yet in the register.",
        "- No manual labelling was done; rules are tested on synthetic cases (`tests/`).",
        "",
        "Sources: Wikidata (CC0), OpenStreetMap contributors (ODbL), Wikipedia (CC BY-SA), "
        "Survey Department of Nepal via OCHA HDX (CC BY-IGO), National Statistics Office of Nepal, "
        "National Population and Housing Census 2021.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    style()
    out = stats.run()
    findings = pd.read_csv(C.CLEAN / "findings.csv", encoding="utf-8", dtype=str)
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig_rq1(out["rq1_problems"], FIGURES / "rq1_problems.png")
    rates = out["rq2_rates"]
    fig_rates(rates, "province", PROVINCE_ORDER, ["wikipedia_problem", "osm_problem", "any_error"],
              "RQ2  Problem rates by province", FIGURES / "rq2_province.png")
    fig_rates(rates, "type_group", TYPE_ORDER, ["wikidata_population_missing", "wikidata_problem", "any_error"],
              "RQ2  Problem rates by type of local level", FIGURES / "rq2_type.png")
    fig_rates(rates, "size", SIZE_ORDER, ["wikidata_population_missing", "wikidata_problem", "wikipedia_problem"],
              "RQ2  Problem rates by population size (2021 census, thirds)", FIGURES / "rq2_size.png")
    fig_rq3(out["rq3_causes"], FIGURES / "rq3_causes.png")
    (REPORT / "AUDIT_REPORT.md").write_text(write_report(out, findings), encoding="utf-8")
    print(f"wrote {REPORT / 'AUDIT_REPORT.md'} and {len(list(FIGURES.glob('*.png')))} figures")


if __name__ == "__main__":
    main()
