"""Day 7 - the 2-page write-up: report/REPORT.md and report/REPORT.pdf.

All numbers are computed here. Audit results use the baseline snapshot taken before any
edit (fixes/findings_before.csv, fixes/palikas_before.csv); the fixes section compares that
baseline with the current audit (data/clean/). Figures for the paper are drawn from the
baseline into report/paper/.

Run:  python -m src.analysis.paper
"""

import re

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.analysis import report as R
from src.analysis import stats
from src.common import config as C
from src.fixes.plan import FIXES
from src.fixes.verify import LOG
from src.match.learned import top1, wilson_low

OUT = C.ROOT / "report"
FIGS = OUT / "paper"
AUTHOR = "Madan Pandey"
REPO = "https://github.com/madaneeyy/nepal-palika-data-audit"
DOI = "10.5281/zenodo.24943845"
TITLE = "How reliable is open data on Nepal's 753 local governments?"
SUBTITLE = "A cross-source audit of Wikidata, OpenStreetMap and Wikipedia"


def pct(x: float) -> str:
    return f"{x:.0%}"


def numbers() -> dict:
    pal, f = stats.load(FIXES / "palikas_before.csv", FIXES / "findings_before.csv")
    out = stats.analyse(pal, f)
    rq1 = out["rq1_problems"].set_index(["kind", "source"])["share_of_palikas"]
    rates = out["rq2_rates"]
    rate = {(r.factor, r.level, r.outcome): r for r in rates.itertuples()}
    causes = out["rq3_causes"].drop(columns="total").set_index("source").sum()
    high = f[f["confidence"] == "high"]

    after_f = pd.read_csv(C.CLEAN / "findings.csv", dtype=str)
    after_f = after_f[after_f["check"].isin(set(f["check"]))]  # checks added later are not part of before/after
    after_err = after_f[(after_f["confidence"] == "high") & (after_f["severity"] == "error")]
    ml = pd.read_csv(C.INTERIM / "ml_vs_rules.csv", dtype={"osm_relation": str})
    ml_lab = pd.read_csv(C.INTERIM / "ml_candidates.csv", dtype={"osm_relation": str}).dropna(subset=["y"])
    log = pd.read_csv(LOG, dtype=str)
    done = log[log["status"].str.startswith("done")]
    wd_status = pd.read_csv(C.INTERIM / "wikidata_status.csv", dtype=str)
    wd = pd.read_csv(C.INTERIM / "wikidata_palikas.csv", dtype=str)
    links = pd.read_csv(C.INTERIM / "palika_links.csv", dtype=str)
    return {
        "out": out, "pal": pal,
        "n": len(pal), "n_items": len(wd_status), "linked": int(links["qid"].notna().sum()),
        "findings_high": len(high), "findings_all": len(f),
        "err_pal": int(pal["any_error"].sum()), "stale_pal": int(pal["any_stale"].sum()),
        "wd_pop_missing": pal["wikidata_population_missing"].mean(),
        "wd_untraceable": rq1[("untraceable", "wikidata")], "wp_outdated": rq1[("outdated", "wikipedia")],
        "osm_contra": rq1[("contradictory", "osm")], "wp_missing": rq1[("missing", "wikipedia")],
        "osm_missing_n": int(high[(high["check"] == "osm_missing_boundary")]["pcode"].nunique()),
        "rate": rate, "causes": causes, "cause_total": int(causes.sum()),
        "vdc_items": int((wd["is_vdc"] == "True").sum()),
        "fixes": len(done), "fix_by": done["platform"].value_counts().to_dict(),
        "err_before": int(((f["confidence"] == "high") & (f["severity"] == "error")).sum()),
        "err_after": len(after_err),
        "errpal_after": int(after_err["pcode"].nunique()),
        "ml_units": int(ml_lab["osm_relation"].nunique()),
        "ml_top1": top1(ml_lab, "p_cv"),
        "ml_low": wilson_low(round(top1(ml_lab, "p_cv") * ml_lab["osm_relation"].nunique()),
                             ml_lab["osm_relation"].nunique()),
        "ml_base": top1(ml_lab.assign(base=ml_lab["sim_best"] + ml_lab["same_district"]), "base"),
        "ml_disagree": int((ml["qid"].notna() & ml["model_qid"].notna() & (ml["qid"] != ml["model_qid"])).sum()),
        "ml_exact": int((ml.loc[ml["match_method"] == "name_same_district", "p_rule_link"] >= 0.5).sum()),
        "ml_exact_n": int((ml["match_method"] == "name_same_district").sum()),
        "left": int((log["status"] == "pending").sum() + (log["status"] == "manual").sum()),
    }


def figures(N: dict) -> None:
    R.style()
    FIGS.mkdir(parents=True, exist_ok=True)
    R.fig_rq1(N["out"]["rq1_problems"], FIGS / "fig1_rq1.png")
    R.fig_rates(N["out"]["rq2_rates"], "type_group", R.TYPE_ORDER,
                ["wikidata_population_missing", "wikidata_problem", "any_error"],
                "RQ2  Problem rates by type of local level", FIGS / "fig2_rq2_type.png")
    R.fig_rq3(N["out"]["rq3_causes"], FIGS / "fig3_rq3.png")


def blocks(N: dict) -> list[tuple]:
    r = N["rate"]
    city, rural = "city (metro + sub-metro)", "rural municipality"

    def rr(factor, level, outcome):
        x = r[(factor, level, outcome)]
        return f"{pct(x.rate)} (95% CI {pct(x.ci_low)}-{pct(x.ci_high)})"

    prov_wp = sorted(((x.rate, x.level) for k, x in r.items() if k[0] == "province" and k[2] == "wikipedia_problem"))
    osm_l = r[("province", "Lumbini", "osm_problem")].rate
    c, ct = N["causes"], N["cause_total"]
    fb = N["fix_by"]
    return [
        ("h2", "Why this matters"),
        ("p", f"Since 2017 Nepal has {N['n']} local governments (palikas): metropolitan and sub-metropolitan cities, "
              "municipalities and rural municipalities. They run schools, health posts and local budgets. Search "
              "engines, apps, researchers and AI systems take their facts about them from three open sources: "
              "Wikidata, OpenStreetMap (OSM) and Wikipedia. Nobody had checked how far these sources agree with the "
              "official record, so I asked: <b>RQ1</b> how common are missing, duplicated, outdated, contradictory "
              "and untraceable values in each source; <b>RQ2</b> do problem rates differ by province, type and size; "
              "<b>RQ3</b> are disagreements caused by outdated values, naming differences, or plain errors?"),
        ("h2", "Data and method"),
        ("p", "All inputs are free and open. Wikidata was queried with SPARQL (including statement references), "
              "OSM boundaries came from the Overpass API, and Wikipedia infoboxes from the MediaWiki API. Two official "
              "references serve as ground truth: the Survey Department's register of administrative units "
              "(COD-AB, via OCHA HDX) for names, types and districts, and the National Statistics Office's 2021 "
              "census for population and ward counts."),
        ("p", f"Every record is linked to the {N['n']} units of the official register: OSM boundaries by area overlap "
              "(median intersection-over-union 0.99), census rows by district and name (751 exact, 2 by spelling), "
              f"and Wikidata items by OSM tags and names within the same district ({N['linked']} linked). "
              f"Rule-based checks then produced {N['findings_all']:,} findings, each with a severity "
              "(error, out of date, gap, spelling variant), a cause, and a confidence level. Findings that rest on a "
              f"fuzzy or cross-district match are marked for review; only the {N['findings_high']:,} high-confidence "
              "findings are used below. Group differences are tested with chi-square tests (permutation tests for "
              "small groups), with Holm correction for the 18 tests. No manual labelling was needed: the official "
              "sources provide the reference values, and the rules are covered by 91 unit tests."),
        ("p", f"<b>Checking the matching with machine learning.</b> Because every result depends on the Wikidata "
              "links, I re-did the matching as a classifier and measured it, again without hand labelling (weak "
              "supervision): the labels are the links that OSM mappers and Wikidata editors had recorded "
              f"independently, for {N['ml_units']} local levels. A logistic regression on 21 name, district and type "
              "features, evaluated by cross-validation grouped by local level, ranked the right item first for "
              f"{pct(N['ml_top1'])} of them (95% lower bound {N['ml_low']:.1%}), against {N['ml_base']:.1%} for "
              f"picking the most similar name. It accepts all "
              f"{N['ml_exact_n']} exact-name links made by the rules and disagrees with them on only "
              f"{N['ml_disagree']} local levels. Five of those are two items for one palika. In the sixth, "
              "Bishrampur's OSM boundary carried a neighbouring palika's Nepali name, an error the rules had "
              "missed; it is now a rule of its own."),
        ("h2", "Results"),
        ("p", f"<b>RQ1 - each source fails differently.</b> Wikidata's problem is coverage and provenance: "
              f"{pct(N['wd_pop_missing'])} of local levels have no population on Wikidata, and {pct(N['wd_untraceable'])} "
              "have a district or population statement with no reference, or one that only says \"imported from "
              f"Wikipedia\". Wikipedia's problem is age: {pct(N['wp_outdated'])} of articles carry superseded values, "
              "mostly 2011 census figures or province names from before 2018. OSM is the most complete source "
              f"(all but {N['osm_missing_n']} boundaries present) and contradicts the official register for only "
              f"{N['osm_contra']:.1%} of local levels. In total {N['err_pal']} local levels ({N['err_pal'] / N['n']:.0%}) "
              f"have at least one error and {N['stale_pal']} ({N['stale_pal'] / N['n']:.0%}) at least one out-of-date value."),
        ("fig", FIGS / "fig1_rq1.png", "Figure 1. Share of the 753 local levels with at least one high-confidence "
                                        "finding, by kind of problem and source.", (0.66, 4.4)),
        ("p", f"<b>RQ2 - small places are missing, big places are wrong.</b> Rural municipalities are the least "
              f"complete: {rr('type_group', rural, 'wikidata_population_missing')} have no population on Wikidata, "
              f"against {rr('type_group', city, 'wikidata_population_missing')} of the 17 cities. Cities in turn more "
              f"often carry a Wikidata error or out-of-date value ({rr('type_group', city, 'wikidata_problem')} against "
              f"{pct(r[('type_group', rural, 'wikidata_problem')].rate)}). This is partly exposure: a value has to exist "
              f"to be wrong. Wikipedia staleness depends on the province, from {pct(prov_wp[0][0])} in {prov_wp[0][1]} "
              f"to {pct(prov_wp[-1][0])} in {prov_wp[-1][1]}, and OSM problems concentrate in Lumbini ({pct(osm_l)}). "
              "Overall error rates do not differ by province once corrected for multiple testing."),
        ("fig", FIGS / "fig2_rq2_type.png", "Figure 2. Problem rates by type of local level, with 95% Wilson "
                                             "intervals (17 cities, 276 municipalities, 460 rural municipalities).",
         (1.0, 4.6)),
        ("p", f"<b>RQ3 - most disagreement is out of date, not wrong.</b> Of {ct:,} disagreements, "
              f"{pct(c['outdated'] / ct)} are superseded values, {pct(c['naming'] / ct)} are spelling or "
              f"transliteration differences, and only {pct(c['wrong'] / ct)} are plainly wrong. The wrong ones are few "
              "enough to fix by hand, which made the next step possible."),
        ("fig", FIGS / "fig3_rq3.png", "Figure 3. Causes of the high-confidence disagreements (errors, out-of-date "
                                        "values and spelling variants), by source.", (0.72, 4.6)),
        ("h2", "From audit to fixes"),
        ("p", f"I turned the high-confidence errors into a fix plan and made {N['fixes']} edits by hand, each logged "
              f"with a link to the edit (10 cite the official register): {fb.get('wikidata', 0)} on Wikidata, {fb.get('osm', 0)} on OSM and "
              f"{fb.get('wikipedia', 0)} on Wikipedia. A script confirms each edit on the live sites and logs a link "
              "to it. Two findings came out of this step:"),
        ("li", "<b>Vandalism.</b> The Wikidata item for Gaur municipality had been rewritten on 2 October 2026 as an "
               "Indian youth organisation: new label and description, country changed to India, district and "
               "coordinates removed. It stayed that way for two months until the audit's name check against the "
               "official register flagged it, and I restored it."),
        ("li", f"<b>False duplicates.</b> What looked like duplicate items were mostly old village development "
               f"committees (the units abolished in 2017) that had been given the new municipality's class. "
               f"{N['vdc_items']} items are affected. Merging them, the obvious fix, would have erased the old units, "
               "so I changed the matching rule and removed the wrong class instead."),
        ("p", f"After a full re-download and re-run, high-confidence errors fell from {N['err_before']} to "
              f"{N['err_after']}, and local levels with an error from {N['err_pal']} to {N['errpal_after']}. "
              f"{N['left']} planned fixes are left for review because they need local knowledge or a merge decision."),
        ("h2", "Limits"),
        ("p", "The audit can only call a value wrong where an official reference exists (name, type, district, "
              "population, wards). A name that differs from the register may be a recent rename. Findings that "
              "depend on uncertain matches were excluded rather than verified. All sources change daily, so results "
              "describe one snapshot; a weekly scheduled job re-runs the whole audit to keep them current."),
        ("p", f"<b>Code, data and report:</b> {REPO} (archived: doi:{DOI}). The linked dataset (753 local levels, all findings, per-column "
              "sources) is released under the Open Database License, with credit to OpenStreetMap contributors, "
              "Wikidata, the Survey Department of Nepal (via OCHA HDX), Nepal's National Statistics Office and "
              "Wikipedia contributors."),
    ]


# ------------------------------------------------------------------ renderers
def plain(html: str) -> str:
    return re.sub(r"</?b>", "**", html)


def to_markdown(bl: list[tuple]) -> str:
    lines = [f"# {TITLE}", "", f"*{SUBTITLE}*", ""]
    if AUTHOR:
        lines += [AUTHOR, ""]
    for kind, *rest in bl:
        if kind == "h2":
            lines += [f"## {rest[0]}", ""]
        elif kind == "p":
            lines += [plain(rest[0]), ""]
        elif kind == "li":
            lines += [f"- {plain(rest[0])}"]
        elif kind == "fig":
            lines += ["", f"![{rest[1]}](paper/{rest[0].name})", "", f"*{rest[1]}*", ""]
    return "\n".join(lines).replace("\n\n\n", "\n\n") + "\n"


def to_pdf(bl: list[tuple], path) -> int:
    ink = colors.HexColor(R.INK)
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=9.2, leading=12.1, textColor=ink,
                          alignment=TA_JUSTIFY, spaceAfter=4)
    li = ParagraphStyle("li", parent=body, leftIndent=10, bulletIndent=0, spaceAfter=2)
    h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=10.5, leading=13, textColor=ink,
                        spaceBefore=6, spaceAfter=3)
    title = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=15, leading=18, textColor=ink, spaceAfter=2)
    sub = ParagraphStyle("s", fontName="Helvetica", fontSize=10, leading=13, textColor=colors.HexColor(R.INK_2),
                         spaceAfter=8)
    cap = ParagraphStyle("c", parent=body, fontSize=7.8, leading=9.6, textColor=colors.HexColor(R.INK_2),
                         alignment=0, spaceAfter=6)
    story = [Paragraph(TITLE, title), Paragraph(SUBTITLE + (f" &middot; {AUTHOR}" if AUTHOR else ""), sub)]
    width = A4[0] - 3.6 * cm
    for kind, *rest in bl:
        if kind == "h2":
            story.append(Paragraph(rest[0], h2))
        elif kind == "p":
            story.append(Paragraph(rest[0], body))
        elif kind == "li":
            story.append(Paragraph(rest[0], li, bulletText="•"))
        elif kind == "fig":
            img = Image(str(rest[0]))
            share, max_h = rest[2] if len(rest) > 2 else (0.78, 6.2)
            scale = min(width * share / img.imageWidth, max_h * cm / img.imageHeight)
            img.drawWidth, img.drawHeight = img.imageWidth * scale, img.imageHeight * scale
            t = Table([[img], [Paragraph(rest[1], cap)]], colWidths=[width])
            t.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 1),
                                   ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
            story += [KeepTogether([Spacer(1, 2), t]), Spacer(1, 3)]
    pages = []
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.4 * cm, title=TITLE, author=AUTHOR or "",
                            subject=SUBTITLE)

    def footer(canvas, d):
        pages.append(d.page)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor(R.INK_2))
        canvas.drawRightString(A4[0] - 1.8 * cm, 0.8 * cm, f"{d.page}")
        canvas.drawString(1.8 * cm, 0.8 * cm, REPO.removeprefix("https://"))

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return max(pages)


def main() -> None:
    N = numbers()
    figures(N)
    bl = blocks(N)
    (OUT / "REPORT.md").write_text(to_markdown(bl), encoding="utf-8")
    pages = to_pdf(bl, OUT / "REPORT.pdf")
    words = len(re.sub(r"<[^>]+>", "", " ".join(b[1] for b in bl if b[0] in ("p", "li"))).split())
    print(f"wrote {OUT / 'REPORT.md'} and REPORT.pdf: {pages} pages, {words} words")


if __name__ == "__main__":
    main()
