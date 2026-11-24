"""Is the NIST CO2 data good enough for a CO2 case study? Two checks, numbers only.

Run from the top folder, after nist/nist_isotherms.py:
    ~/.venvs/mof/bin/python nist/co2_check.py --csv-dir "$CSV_DIR"

1. Agreement between measurements: for frameworks with several isotherms near room temperature (293-303 K),
   uptake read off each isotherm at 0.15 bar and 1 bar (linear interpolation inside the measured range only,
   never extrapolated), converted to mmol/g where the unit allows it. The spread across isotherms of the same
   framework says how far one measured value can be trusted.
2. Measured vs simulated: NIST uptake at 0.15 bar vs ARC-MOF's simulated post-combustion uptake (mmol/g)
   for the same refcode family, using medium/high links only. ARC-MOF simulates a CO2/N2 mixture, so this is a
   like-for-like check only roughly (stated in the output).
3. Simulated vs simulated: Boyd-Woo binary CO2/N2 (0.15/0.85 bar, 298 K) vs ARC-MOF DB0 post-combustion uptake,
   compared as the median over all variants of the same parent (building blocks + net); ARC's sym.N does not
   match Boyd-Woo's, so single structures are not paired. Same nominal conditions, different simulation setups.
4. ToBaCCo (MOFX-DB extract): which gases it holds.
Writes results/nist/co2_check.md and co2_uptake_per_isotherm.csv.
"""
import argparse, json, re
from pathlib import Path

import numpy as np, pandas as pd

STACK = Path(__file__).resolve().parents[1]
OUT = STACK / "results" / "nist"
TO_BAR = {"bar": 1.0, "kpa": 0.01, "pa": 1e-5, "mpa": 10.0, "atm": 1.01325, "torr": 1.01325 / 760,
          "mmhg": 1.01325 / 760, "psi": 0.0689476, "mbar": 0.001}
# Papers whose isotherms are simulated although NIST leaves the category empty: named papers checked by hand,
# plus journals that publish simulation (J. Mol. Model., Mol. Simul., J. Chem. Theory Comput., J. Chem. Phys.).
SIM_PAPERS = {"10.1021/jp3062527"}   # Chen, Morrison, Duren, J. Phys. Chem. C 2012: GCMC on open metal sites
# jp3062527 also reprints a measured curve: its Isotherm1-1 (354.8 "mmol/g" at 1 bar) is Dietzel 2009
# (10.1039/b911242a, Fig 2e) excess uptake in mg/g, about 8.1 mmol/g. NIST does not hold Dietzel 2009, so the
# whole paper stays excluded (checked).
SIM_JOURNALS = r"^10\.1007/s00894|^10\.1080/0892702|^10\.1021/ct\d|^10\.1063/"
MAX_PLAUSIBLE_015BAR = 10.0  # mmol/g CO2 at 0.15 bar: Mg-MOF-74, among the strongest, is ~6-7
MAX_PLAUSIBLE_1BAR = 15.0   # mmol/g CO2 at 1 bar, room temperature: the best MOFs reach ~8-9; above 15 = unit error
TO_MMOL_G = {"mmol/g": 1.0, "mol/g": 1000.0, "cm3(STP)/g": 1 / 22.414, "ml/g": 1 / 22.414, "mg/g": 1 / 44.01}


def uptake_at(points, p):
    a = np.array(points, dtype=float)
    if a.ndim != 2 or len(a) < 2:
        return np.nan
    a = a[np.argsort(a[:, 0], kind="stable")]
    if not (a[0, 0] <= p <= a[-1, 0]):
        return np.nan
    return float(np.interp(p, a[:, 0], a[:, 1]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv-dir", required=True, type=Path)
    a = ap.parse_args()
    iso = pd.read_csv(OUT / "nist_isotherms.csv")
    mats = pd.read_csv(OUT / "nist_materials.csv")
    links = pd.read_csv(OUT / "nist_material_links.csv")
    L = ["# NIST CO2: can the data carry a case study?", ""]

    # unit / pressure sanity
    bad_p = iso.pressure_max > 1000            # "bar" above 1,000 bar: almost surely Pa or kPa mislabelled
    L += [f"- Isotherms: {len(iso):,}; pressure above 1,000 'bar' (unit error, likely Pa/kPa): {int(bad_p.sum())}",
          f"- Simulated or modelled by NIST's own label: {int(iso.nist_category.isin(['sim', 'mod']).sum())}"]
    doi_lc = iso.paper_doi.astype(str).str.lower()
    sim_unlabelled = iso.nist_category.eq("not stated") & (doi_lc.isin(SIM_PAPERS) | doi_lc.str.contains(SIM_JOURNALS))
    L.append(f"- Simulated but not labelled by NIST (known paper or simulation journal; dropped): "
             f"{int(sim_unlabelled.sum())} isotherms from {iso[sim_unlabelled].paper_doi.nunique()} papers")
    L.append("  - 10.1021/jp3062527 also reprints Dietzel 2009 (10.1039/b911242a) measured excess uptake in mg/g "
             "under mmol/g (354.8 at 1 bar, about 8.1 mmol/g); NIST does not hold that paper, so it stays out")
    keep = (~bad_p) & (~iso.nist_category.isin(["sim", "mod"])) & (~sim_unlabelled) & iso.temperature_K.between(293, 303) \
           & iso.adsorption_units.isin(TO_MMOL_G)
    t = iso[keep].copy()
    L.append(f"- Usable for the check (293-303 K, unit convertible to mmol/g, measured or not stated, sane pressure): {len(t):,}")
    f = t.adsorption_units.map(TO_MMOL_G)
    # pressures to bar (every isotherm in today's table says "bar"; converted anyway so other units are safe)
    pf = t.pressure_units.astype(str).str.strip().str.lower().map(TO_BAR)
    L.append(f"- Pressure units in the usable set: {t.pressure_units.value_counts().to_dict()}"
             f" (unknown units dropped: {int(pf.isna().sum())})")
    t, f, pf = t[pf.notna()], f[pf.notna()], pf[pf.notna()]
    pts = [[[pp * k, q] for pp, q in json.loads(x)] for x, k in zip(t.points_json, pf)]
    for p in (0.15, 1.0):
        t[f"q_{p}bar"] = [uptake_at(x, p) * k for x, k in zip(pts, f)]
    # screen on every point up to ~1 bar too: isotherms that stop just short of 1 bar have no 1 bar value
    t["q_max_le1bar"] = [max([q * k for pp, q in x if pp <= 1.05], default=np.nan) for x, k in zip(pts, f)]
    implaus = (t["q_1.0bar"] > MAX_PLAUSIBLE_1BAR) | (t["q_max_le1bar"] > MAX_PLAUSIBLE_1BAR) \
              | (t["q_0.15bar"] > MAX_PLAUSIBLE_015BAR)
    L.append(f"- Implausible uptake (> {MAX_PLAUSIBLE_1BAR:g} mmol/g at or below 1 bar, or > {MAX_PLAUSIBLE_015BAR:g} at 0.15 bar,"
             f" room temperature; dropped): "
             f"{int(implaus.sum())} isotherms from {t[implaus].paper_doi.nunique()} paper(s): "
             f"{', '.join(sorted(t[implaus].paper_doi.astype(str).unique()))}")
    t = t[~implaus].copy()
    # framework = matched name for own-name links at medium/high
    fw = mats[(mats.best_relation == "same_framework") & mats.best_confidence.isin(["high", "medium"])]
    fw = fw.set_index("material").matched_name.fillna(pd.Series(fw.material.values, index=fw.material))
    t["framework"] = t.material.map(fw)
    t.to_csv(OUT / "co2_uptake_per_isotherm.csv", index=False,
             columns=["isotherm_id", "paper_doi", "material", "framework", "temperature_K", "adsorption_units",
                      "nist_category", "q_0.15bar", "q_1.0bar"])

    L += ["", "## 1. Same framework, different measurements (mmol/g, 293-303 K)", "",
          "| framework | isotherms at 1 bar | papers | median 1 bar | 10th-90th percentile | max/min | median 0.15 bar |",
          "|---|---:|---:|---:|---|---:|---:|"]
    g = t.dropna(subset=["framework", "q_1.0bar"]).groupby("framework")
    rows = []
    for name, d in g:
        if len(d) < 5:
            continue
        q = d["q_1.0bar"]
        q15 = t[(t.framework == name)]["q_0.15bar"].dropna()
        rows.append((len(d), name, d.paper_doi.nunique(), q.median(), q.quantile(.1), q.quantile(.9),
                     q.max() / q[q > 0].min() if (q > 0).any() else np.nan, q15.median() if len(q15) else np.nan))
    cv = []
    for n, name, npap, med, lo, hi, ratio, m15 in sorted(rows, reverse=True):
        L.append(f"| {name} | {n} | {npap} | {med:.2f} | {lo:.2f}-{hi:.2f} | {ratio:.1f} | {m15:.2f} |")
        cv.append((hi - lo) / med if med else np.nan)
    if cv:
        L += ["", f"Median relative spread (10th-90th percentile width / median) across these frameworks: {np.nanmedian(cv):.0%}"]

    # 2. measured vs ARC-MOF simulated
    # Source: arc_mof_exp_final.csv, the ARC-MOF table the graph holds. One refcode family has several ARC records
    # (CoRE-derived "_clean" = all solvent removed, "_freeONLY" = only free solvent removed; CSD-derived "_P1",
    # "_P1_charged", "_P1_H" ...). Measured isotherms are on activated samples, so the rule is: take the fully
    # desolvated record (_clean, else a plain _P<n>); fall back to the median of whatever records exist.
    arc = pd.read_csv(a.csv_dir / "arc_mof_exp_final.csv", usecols=["Name", "post_combustion_vsa_mmol_g_uptake"])
    nm = arc.Name.astype(str)
    arc["family"] = nm.str.extract(r"^DB1[24]-([A-Za-z]{6})")[0].str.upper()
    arc["variant"] = np.select([nm.str.contains(r"_clean$"), nm.str.contains(r"_P\d+$"), nm.str.contains(r"_freeONLY$")],
                               [0, 1, 2], 3)
    arc = arc.dropna(subset=["family", "post_combustion_vsa_mmol_g_uptake"])
    best_v = arc.groupby("family").variant.transform("min")
    rules = {"desolvated record first (used)": arc[arc.variant == best_v].groupby("family").post_combustion_vsa_mmol_g_uptake.median(),
             "median of all records": arc.groupby("family").post_combustion_vsa_mmol_g_uptake.median()}
    lk = links[(links.target_source == "refcode family") & links.confidence.isin(["high", "medium"])
               & (links.relation == "same_framework")]
    meas = t.dropna(subset=["q_0.15bar"]).groupby("material")["q_0.15bar"].median()
    L += ["", "## 2. Measured (NIST, 0.15 bar pure CO2) vs simulated (ARC-MOF, post-combustion CO2/N2 mixture)", "",
          f"- ARC-MOF source: arc_mof_exp_final.csv (the table in the graph), {arc.family.nunique():,} refcode families",
          "", "| ARC record rule | frameworks | Spearman | simulated/measured median (10th-90th) |", "|---|---:|---:|---|"]
    for i, (rule, arc_f) in enumerate(rules.items()):
        sim = lk.assign(sim=lk.target_id.map(arc_f)).dropna(subset=["sim"]).groupby("material").sim.median()
        both = pd.concat([meas.rename("measured"), sim.rename("simulated")], axis=1).dropna()
        if len(both) < 3:
            L.append(f"| {rule} | {len(both)} | - | - |")
            continue
        rho = both.measured.rank().corr(both.simulated.rank())
        ratio = (both.simulated / both.measured).replace([np.inf, -np.inf], np.nan).dropna()
        L.append(f"| {rule} | {len(both)} | {rho:.2f} | {ratio.median():.2f} ({ratio.quantile(.1):.2f}-{ratio.quantile(.9):.2f}) |")
        if i == 0:
            both.round(3).to_csv(OUT / "co2_measured_vs_arc.csv")
    mvn = OUT / "model_vs_nist.md"
    if mvn.exists():
        line = next((x for x in mvn.read_text().splitlines() if "with an ARC-MOF simulation" in x), "")
        if line:
            import re as _re
            nums = _re.findall(r"simulation: (\d+); Spearman vs measured (-?[\d.]+)", line)
            if nums:
                L.append(f"| full ARC process data, all records (mof-descriptors, model_vs_nist.py; not in the graph) "
                         f"| {nums[0][0]} | {float(nums[0][1]):.2f} | not computed |")
    L += ["", "Reading: the record rule hardly matters (same frameworks, same Spearman). What moves the result is which",
          "frameworks enter: the fuller ARC copy reaches 22 frameworks and the rank correlation falls from 0.34 to 0.03. With 16-22",
          "frameworks there is no stable agreement between measured and simulated 0.15 bar uptake to report;",
          "simulated values sit several times above measured ones. The graph's table stays the source for this check."]
    # 3. Boyd-Woo vs ARC-MOF DB0
    col = "CO2_binary_uptake_P0.15bar_T298K [mmol/g]"
    b = pd.read_csv(a.csv_dir / "tobassco_final.csv", usecols=["MOFname", col, "void_fraction"])
    nb = len(b); b = b[b.void_fraction >= 0]
    b["parent"] = b.MOFname.str.replace(r"_sym\.\d+$", "", regex=True).str.replace(r"^str_", "", regex=True)
    bp = b.groupby("parent")[col].median()
    arc0 = pd.read_csv(a.csv_dir / "arc_mof_exp_final.csv", usecols=["Name", "DB_num", "post_combustion_vsa_mmol_g_uptake"])
    arc0 = arc0[arc0.DB_num == "DB0"].copy()
    m = arc0.Name.str.extract(r"^DB0-(m\d+_o\d+_o\d+)_f\d+_(\w+?)\.sym\.\d+$")
    arc0["parent"] = m[0] + "_" + m[1]
    ap = arc0.groupby("parent").post_combustion_vsa_mmol_g_uptake.median()
    j = pd.concat([bp.rename("boyd_woo"), ap.rename("arc")], axis=1).dropna()
    ratio = j.arc / j.boyd_woo
    L += ["", "## 3. Simulated vs simulated: Boyd-Woo vs ARC-MOF (CO2/N2 15:85, 298 K, per parent family)", "",
          f"- Boyd-Woo rows dropped as invalid (void fraction -1, incl. the 363 fill value): {nb - len(b)}",
          f"- Parent families in both: {len(j):,} (Boyd-Woo {len(bp):,}, ARC DB0 {len(ap):,})",
          f"- Spearman rank correlation {j.boyd_woo.rank().corr(j.arc.rank()):.2f}; ARC/Boyd-Woo ratio median {ratio.median():.2f}"
          f" (10th-90th percentile {ratio.quantile(.1):.2f}-{ratio.quantile(.9):.2f}); within 20%: {((ratio - 1).abs() < .2).mean():.0%}"]
    j.round(3).to_csv(OUT / "co2_boydwoo_vs_arc.csv")
    # 4. ToBaCCo gases
    tb = pd.read_csv(a.csv_dir / "tobacco_final3.csv", usecols=["adsorbates"]).adsorbates.astype(str)
    gases = {g: int(tb.str.contains(k).sum()) for g, k in
             [("CO2", "CURLTUGMZLYLDI"), ("CH4", "VNWKTOKETHGBQD"), ("Kr", "Krypton"), ("Xe", "Xenon"), ("N2", "IJGRMHOSHXDMSA")]}
    L += ["", f"## 4. ToBaCCo (MOFX-DB extract, {len(tb):,} structures): structures holding each gas: {gases}"]
    (OUT / "co2_check.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
