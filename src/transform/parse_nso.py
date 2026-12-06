"""Day 5 - parse the NSO census tables and link them to the official register (HDX pcodes).

NSO and the Survey Department (HDX) number districts differently (NSO district 2 is
Sankhuwasabha, HDX NP0102 is Panchthar), so rows are linked by name: district through the
canonical district resolver, then the local level within its district by exact name key, then
by mutual best name similarity (>= MIN_SIMILARITY).

Output: data/interim/nso_palikas.csv - one row per NSO local level: population (2021),
households, male, female, ward count, NSO type, and the linked pcode.

Run:  python -m src.transform.parse_nso
"""

import pandas as pd

from src.common import config as C
from src.transform.districts import DistrictResolver
from src.transform.text import name_key, name_similarity, type_from_english

MIN_SIMILARITY = 0.6
INSTITUTIONAL = 99  # NSO code for the per-district institutional population row


def load_population() -> pd.DataFrame:
    d = pd.read_csv(C.RAW_NSO / "Indv01_PopulationBySex.csv")
    d = d[(d["gapa"] > 0) & (d["gapa"] != INSTITUTIONAL)]
    return d.rename(columns={"dist": "nso_dist", "gapa": "nso_gapa", "dname": "nso_district",
                             "gapaname": "nso_name", "total": "population", "nHhld": "households"})[
        ["nso_dist", "nso_gapa", "nso_district", "nso_name", "population", "households", "male", "female"]]


def load_wards() -> pd.DataFrame:
    frames = []
    for p in range(1, 8):
        w = pd.read_excel(C.RAW_NSO / f"ward_P{p}.xlsx", header=None, skiprows=3).iloc[:, :5]
        w.columns = ["prov", "nso_dist", "nso_gapa", "area", "ward"]
        frames.append(w)
    w = pd.concat(frames)
    w = w[pd.to_numeric(w["ward"], errors="coerce").notna()]
    w = w.astype({"nso_dist": int, "nso_gapa": int})
    w = w[(w["nso_gapa"] > 0) & (w["nso_gapa"] != INSTITUTIONAL)]
    return w.groupby(["nso_dist", "nso_gapa"]).agg(wards=("ward", "nunique"), ward_max=("ward", "max")).reset_index()


def link_to_register(nso: pd.DataFrame, hdx: pd.DataFrame) -> pd.DataFrame:
    """Add pcode, link method and similarity to each NSO row (within its district)."""
    hdx = hdx[hdx["official_type"] != "protected_area"].assign(key=lambda d: d["official_name"].map(name_key))
    nso = nso.assign(key=nso["nso_name"].map(name_key), pcode=None, link_method=None, link_similarity=None)
    for d, g in nso.groupby("district_qid"):
        cand = hdx[hdx["district_qid"] == d]
        exact = {k: p for k, p in zip(cand["key"], cand["pcode"], strict=True)}
        open_nso, used = [], set()
        for i, k in g["key"].items():
            if k in exact and exact[k] not in used:
                nso.loc[i, ["pcode", "link_method", "link_similarity"]] = [exact[k], "exact", 1.0]
                used.add(exact[k])
            else:
                open_nso.append(i)
        rest = cand[~cand["pcode"].isin(used)]
        scores = {(i, p): name_similarity(nso.at[i, "key"], k)
                  for i in open_nso for p, k in zip(rest["pcode"], rest["key"], strict=True)}
        best_n = {i: max(((s, p) for (j, p), s in scores.items() if j == i), default=(0, None)) for i in open_nso}
        best_h = {}
        for (i, p), s in scores.items():
            if s > best_h.get(p, (0, None))[0]:
                best_h[p] = (s, i)
        for i, (s, p) in best_n.items():
            if p and s >= MIN_SIMILARITY and best_h[p][1] == i:
                nso.loc[i, ["pcode", "link_method", "link_similarity"]] = [p, "similar", round(s, 3)]
    return nso.drop(columns="key")


def main() -> None:
    res = DistrictResolver.load()
    nso = load_population().merge(load_wards(), on=["nso_dist", "nso_gapa"], how="left")
    resolved = nso["nso_district"].map(lambda n: res.resolve(n)[0])
    nso["district_qid"] = resolved.where(resolved.map(res.is_canonical))
    nso["nso_type"] = nso["nso_name"].map(type_from_english)
    hdx = pd.read_csv(C.INTERIM / "hdx_units.csv", encoding="utf-8", dtype=str)
    nso = link_to_register(nso, hdx)
    nso.to_csv(C.INTERIM / "nso_palikas.csv", index=False, encoding="utf-8")

    official = hdx.set_index("pcode")
    linked = nso[nso["pcode"].notna()]
    type_agree = (linked["nso_type"] == linked["pcode"].map(official["official_type"])).sum()
    print("NSO census 2021 (local levels)")
    print(f"  rows: {len(nso)}; population {nso['population'].sum():,}; wards {int(nso['wards'].sum()):,}")
    print(f"  districts resolved: {nso['district_qid'].notna().sum()}/{len(nso)}")
    print(f"  linked to the official register: {len(linked)} ({linked['link_method'].value_counts().to_dict()})")
    print(f"  type agrees with the register: {type_agree}/{len(linked)}")
    print("  not linked:", nso.loc[nso["pcode"].isna(), ["nso_district", "nso_name"]].values.tolist())
    print("  similar-name links:", linked.loc[linked["link_method"] == "similar", ["nso_name", "pcode"]]
          .assign(official=lambda d: d["pcode"].map(official["official_name"])).drop(columns="pcode").values.tolist())


if __name__ == "__main__":
    main()
