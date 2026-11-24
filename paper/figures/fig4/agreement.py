"""How well the sources agree on pore size for the same crystal: the numbers behind Figure 4b.

Run from the top folder:
    CSV_DIR=results/inputs_release_20261118_by_framework
    ~/.venvs/mof/bin/python figures/fig4/agreement.py --csv-dir "$CSV_DIR"

Records are paired by exact CSD refcode (the identity rule for experimental MOFs); where a source has
several structures for one refcode, their median is used. Each cell of the grid is one pair of sources:
the colour and the number give the Spearman rank correlation of their pore-limiting diameters (PLD),
and n is the number of shared refcodes. Pairs sharing fewer than --min-n refcodes are left grey.
Writes agreement_numbers.md next to this script: every pair, for the PLD and the largest cavity diameter (LCD),
with the median difference (figures/fig4/fig4.py draws panel (a) from it). The standalone grids go to
figures/variants/ (agreement_pld) and figures/si/ (agreement_lcd, for the Supporting Information).

CSD licence: only correlations, medians and counts leave this machine; no per-refcode values are written.
"""
import argparse, re
from pathlib import Path

import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sys; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import style  # Arial/Helvetica, 7-8 pt text, RSC column widths (figures/style.py)

HERE = Path(__file__).resolve().parent
STACK = HERE.parents[1]
REFCODE = re.compile(r"^[A-Z]{6}([0-9]{2})?$")
C_DARK, C_MID, C_NA = "#2D2D2D", "#7A7A7A", "#EEEEEE"
# These four computed PLD on CoRE MOF structure files (ARC-MOF's experimental entries and MOFSimplify's
# features were built from CoRE 2019 structures; their values match CoRE 2019 exactly in the median).
CORE_FILES = ["CoRE 2019", "CoRE 2025", "ARC-MOF", "MOFSimplify"]


def refcode(s):
    s = s.astype(str).str.strip().str.upper()
    return s.where(s.str.match(REFCODE))


def per_refcode(df, rc, cols):
    """Median PLD and LCD per exact refcode."""
    out = pd.DataFrame({"refcode": refcode(rc), "pld": pd.to_numeric(df[cols[0]], errors="coerce"),
                        "lcd": pd.to_numeric(df[cols[1]], errors="coerce")}).dropna(subset=["refcode"])
    return out.groupby("refcode")[["pld", "lcd"]].median()


def load(d):
    S = {}
    c = pd.read_csv(d / "csd_final2.csv", usecols=["CSD refcode", "pore_limiting_diameter", "max_pore_diameter"],
                    low_memory=False)  # CSD Pore Analyser: max_pore_diameter plays the role of LCD
    S["CSD"] = per_refcode(c, c["CSD refcode"], ["pore_limiting_diameter", "max_pore_diameter"])
    c = pd.read_csv(d / "core2019final2.csv", usecols=["csd_refcode", "PLD", "LCD"], low_memory=False)
    S["CoRE 2019"] = per_refcode(c, c.csd_refcode, ["PLD", "LCD"])
    c = pd.read_csv(d / "CR_CoRE_MOF_2025_merged_output2.csv", usecols=["csd_refcode", "PLD (Å)", "LCD (Å)"], low_memory=False)
    S["CoRE 2025"] = per_refcode(c, c.csd_refcode, ["PLD (Å)", "LCD (Å)"])
    a = pd.read_csv(d / "arc_mof_exp_final.csv", usecols=["Name", "Experimental", "Df", "Di"], low_memory=False)
    a = a[a.Experimental.astype(str).str.upper().isin(["TRUE", "T", "1"])]
    S["ARC-MOF"] = per_refcode(a, a.Name.astype(str).str.extract(r"^DB1[24]-([A-Za-z]{6}[0-9]{0,2})")[0], ["Df", "Di"])
    t = pd.read_csv(d / "full_TSD_data_edited.csv", usecols=["refcode", "Df (Å)", "Di (Å)"], low_memory=False)
    S["MOFSimplify"] = per_refcode(t, t.refcode, ["Df (Å)", "Di (Å)"])
    q = pd.read_csv(d / "qmoffinal.csv", usecols=["name", "csdrefcode", "info.pld", "info.lcd"], low_memory=False)
    rc = q.name.astype(str).str.extract(r"^([A-Za-z]{6}[0-9]{0,2})(?:_|$)")[0].fillna(q.csdrefcode)
    S["QMOF"] = per_refcode(q, rc, ["info.pld", "info.lcd"])
    b = pd.read_csv(d / "bio_final.csv", usecols=["Refcode", "pore_limiting_diameter", "largest_cavity_diameter"])
    S["Bio-MOF"] = per_refcode(b, b.Refcode, ["pore_limiting_diameter", "largest_cavity_diameter"])
    return S


def spearman(x, y):
    return pd.Series(np.asarray(x)).rank().corr(pd.Series(np.asarray(y)).rank())


def pairs(S, prop):
    names = list(S)
    rows = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            j = S[a][[prop]].join(S[b][[prop]], lsuffix="_a", rsuffix="_b", how="inner").dropna()
            rows.append(dict(a=a, b=b, n=len(j), rho=spearman(j[prop + "_a"], j[prop + "_b"]) if len(j) > 2 else np.nan,
                             median_diff=float(np.median(j[prop + "_b"] - j[prop + "_a"])) if len(j) else np.nan,
                             within_05=float(np.mean(np.abs(j[prop + "_b"] - j[prop + "_a"]) <= 0.5)) if len(j) else np.nan))
    return pd.DataFrame(rows)


def grid(ax, names, pr, min_n, title):
    k = len(names)
    cmap = plt.get_cmap("viridis")  # perceptually uniform; no blue scales
    for _, r in pr.iterrows():
        i, j = names.index(r.b), names.index(r.a)  # lower triangle: row = later source, column = earlier
        ok = r.n >= min_n
        ax.add_patch(plt.Rectangle((j, k - 1 - i), 1, 1, color=cmap(np.clip((r.rho - 0.3) / 0.7, 0, 1)) if ok else C_NA, lw=0))
        if ok:
            rgb = cmap(np.clip((r.rho - 0.3) / 0.7, 0, 1))[:3]
            col = C_DARK if 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2] > 0.45 else "white"  # readable on the cell
            ax.text(j + 0.5, k - 1 - i + 0.6, f"{r.rho:.2f}", ha="center", va="center", fontsize=7.5, color=col, weight="bold")
            ax.text(j + 0.5, k - 1 - i + 0.27, f"{r.n:,}", ha="center", va="center", fontsize=6, color=col)
        else:
            ax.text(j + 0.5, k - 1 - i + 0.5, f"{r.n:,}", ha="center", va="center", fontsize=6, color=C_MID)
    for i in range(1, k):  # row labels
        ax.text(-0.08, k - 1 - i + 0.5, names[i], ha="right", va="center", fontsize=7, color=C_DARK)
    for j in range(k - 1):  # column labels
        ax.text(j + 0.4, k - 0.92, names[j], ha="left", va="bottom", fontsize=7, color=C_DARK, rotation=35,
                rotation_mode="anchor")
    ax.text(k - 1.05, k - 1.1, f"bold: Spearman ρ\nsmall: shared refcodes\ngrey: fewer than {min_n} shared",
            ha="right", va="top", fontsize=6.5, color=C_MID, linespacing=1.35)  # key, in the empty upper triangle
    ax.set_xlim(-0.05, k - 1); ax.set_ylim(-0.05, k - 0.9)
    ax.set_aspect("equal"); ax.axis("off")
    ax.set_title(title, loc="left", x=-0.25, y=1.17)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv-dir", required=True, type=Path, help="folder of the exported tables")
    ap.add_argument("--min-n", type=int, default=100, help="smallest number of shared refcodes for a cell")
    ap.add_argument("--out", default=HERE, type=Path, help="folder for agreement_numbers.md")
    ap.add_argument("--figures", default=HERE.parent / "variants", type=Path, help="folder for the PLD grid")
    ap.add_argument("--si", default=HERE.parent / "si", type=Path, help="folder for the LCD grid")
    a = ap.parse_args()
    for d in (a.out, a.figures, a.si):
        d.mkdir(parents=True, exist_ok=True)
    S = load(a.csv_dir)
    names = list(S)
    pld, lcd = pairs(S, "pld"), pairs(S, "lcd")

    for prop, name, title, folder in ((pld, "agreement_pld", "Pore-limiting diameter, same CSD refcode", a.figures),
                                      (lcd, "agreement_lcd", "Largest cavity diameter, same CSD refcode", a.si)):
        fig = plt.figure(figsize=(style.SINGLE, 3.3))                # RSC single column (8.3 cm)
        ax = fig.add_axes([0.2, 0.01, 0.795, 0.80])
        grid(ax, names, prop, a.min_n, title)
        style.save(fig, folder, name)

    def table(df, prop):
        rows = [f"### {prop}", "", "| Pair | Shared refcodes | Spearman ρ | Median difference, second minus first (Å) | Within 0.5 Å |",
                "|---|---|---|---|---|"]
        for r in df.sort_values("rho", ascending=False).itertuples():
            if r.n:
                rows.append(f"| {r.a} vs {r.b} | {r.n:,} | {r.rho:.2f} | {r.median_diff:+.2f} | {r.within_05:.0%} |")
        return rows + [""]

    ok = pld[pld.n >= a.min_n].sort_values("rho")
    lo, hi = ok.iloc[0], ok.iloc[-1]
    csd = ok[(ok.a == "CSD") | (ok.b == "CSD")]
    within = ok[ok.a.isin(CORE_FILES) & ok.b.isin(CORE_FILES)]
    qmof = ok[((ok.a == "QMOF") & ok.b.isin(CORE_FILES)) | ((ok.b == "QMOF") & ok.a.isin(CORE_FILES))]
    csd_core = csd[csd.a.isin(CORE_FILES) | csd.b.isin(CORE_FILES)]
    rng = lambda d, c="rho", f="{:.2f}": f"{f.format(d[c].min())}–{f.format(d[c].max())}"
    lines = ["# Pore-size agreement numbers (Figure 4b; aggregates only, no per-refcode values)", ""] + table(pld, "Pore-limiting diameter (PLD)")
    lines += table(lcd, "Largest cavity diameter (LCD)")
    lines += ["### Refcodes with a value, per source", "", "| Source | PLD | LCD |", "|---|---|---|"]
    lines += [f"| {s} | {int(S[s].pld.notna().sum()):,} | {int(S[s].lcd.notna().sum()):,} |" for s in names] + [""]
    lines += ["## How to read it", "",
              "Each square is one pair of sources. The number is the Spearman rank correlation of their pore-limiting "
              "diameters for the crystals both hold (1 = same ordering, 0 = unrelated); the small number below it is "
              "how many crystals they share. Yellow means close agreement, dark purple poor agreement. Grey squares share too few crystals to compare. The yellow block "
              "is the four sources that ran the pore calculation on the same CoRE MOF versions of the structures.", "",
              "## Caption draft", "",
              f"Agreement between sources on the pore-limiting diameter (PLD) of the same crystal, paired by exact Cambridge "
              f"Structural Database (CSD) refcode (bold: Spearman rank correlation ρ; small: number of shared refcodes; pairs with fewer than "
              f"{a.min_n} shared refcodes in grey). Agreement follows the version of the structure rather than the source: the four "
              f"sources that computed PLD on the CoRE MOF versions agree almost perfectly (ρ = {rng(within)}); QMOF, "
              f"which re-optimised the structures with density functional theory, agrees with them at ρ = {rng(qmof)}; "
              f"CSD, which reports PLD on the deposited structure with guest molecules in place, agrees with every source at "
              f"ρ = {rng(csd)} and is {rng(csd_core, 'median_diff', '{:.1f}')} Å smaller than the CoRE-based values in the "
              f"median (Supporting Information).", ""]
    (a.out / "agreement_numbers.md").write_text("\n".join(lines))
    print("\n".join(lines))
    print(f"\nWrote {a.out}/agreement_numbers.md, {a.figures}/agreement_pld and {a.si}/agreement_lcd (.pdf, .tiff, .png)")


if __name__ == "__main__":
    main()
