"""Supporting Information figure: where CSD and CoRE disagree on pore-limiting diameter (PLD), and why.

Run from the top folder:
    CSV_DIR=results/inputs_release_20261118_by_framework
    ~/.venvs/mof/bin/python figures/si/pld_gap.py --csv-dir "$CSV_DIR"

Pairs records by exact CSD refcode (the identity rule for experimental MOFs). CoRE gives up to two
structures per refcode (all-solvent-removed and free-solvent-removed); their median PLD is used.
Panel (a): median and interquartile range of CoRE minus CSD PLD, binned by CSD PLD, for CoRE 2019 and
CoRE 2025. Panel (b): the same for CoRE 2025 minus CoRE 2019, as a control. If csd/out/pores.csv from
the CSD pore check exists, panel (a) also shows that check's medians before and after removing guests.

CSD licence: the figure and pld_gap_numbers.md (next to this script) hold only binned statistics. The per-refcode table
(results/si_pld_gap/local_only_pairs.csv) stays on this machine; do not copy it to the repo or figshare.
"""
import argparse
from pathlib import Path

import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sys; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import style  # Arial/Helvetica, 7-8 pt text, RSC column widths (figures/style.py)

HERE = Path(__file__).resolve().parent
STACK = HERE.parents[1]
BINS = [0, 1, 2, 3, 4, 6, 10, np.inf]
LABELS = ["<1", "1–2", "2–3", "3–4", "4–6", "6–10", ">10"]
CORE_FLOOR = 2.4  # CoRE MOF selects structures with PLD >= 2.4 Å
C19, C25, C_CHK, C_DARK, C_GRID, C_MID = "#E69F00", "#0072B2", "#D55E00", "#2D2D2D", "#E5E5E5", "#7A7A7A"


JOIN = "family"  # --join framework: panel title says framework

def load(csv_dir):
    csd = pd.read_csv(csv_dir / "csd_final2.csv", usecols=["CSD refcode", "pore_limiting_diameter"], low_memory=False)
    csd = csd.rename(columns={"CSD refcode": "refcode", "pore_limiting_diameter": "pld_csd"}).dropna()
    csd = csd.groupby("refcode", as_index=False).pld_csd.median()
    c25 = pd.read_csv(csv_dir / "CR_CoRE_MOF_2025_merged_output2.csv", usecols=["csd_refcode", "PLD (Å)"], low_memory=False)
    c25 = c25.rename(columns={"csd_refcode": "refcode", "PLD (Å)": "pld_core2025"}).dropna()
    c25 = c25.groupby("refcode", as_index=False).pld_core2025.median()
    c19 = pd.read_csv(csv_dir / "core2019final2.csv", usecols=["csd_refcode", "PLD"], low_memory=False)
    c19 = c19.rename(columns={"csd_refcode": "refcode", "PLD": "pld_core2019"}).dropna()
    c19 = c19.groupby("refcode", as_index=False).pld_core2019.median()
    return csd, c19, c25


def binned(x, y):
    """Median and interquartile range of y - x, binned by x."""
    df = pd.DataFrame({"x": x, "gap": y - x})
    df["bin"] = pd.cut(df.x, BINS, labels=LABELS, right=False)
    g = df.groupby("bin", observed=False).gap
    return pd.DataFrame({"n": g.size(), "median": g.median(), "q25": g.quantile(0.25), "q75": g.quantile(0.75),
                         "larger": g.apply(lambda s: (s > 0).mean() if len(s) else np.nan)})


def summary(x, y):
    return dict(n=len(x), rho=pd.Series(np.asarray(x)).rank().corr(pd.Series(np.asarray(y)).rank()),  # Spearman
                median=float(np.median(y - x)), larger=float(np.mean(y > x)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv-dir", required=True, type=Path, help="folder of the exported tables")
    ap.add_argument("--pore-check", default=STACK / "csd/out/pores.csv", type=Path)
    ap.add_argument("--out", default=HERE, type=Path)
    ap.add_argument("--tables", default=STACK / "results/si_pld_gap", type=Path,
                    help="folder for local_only_pairs.csv (per-refcode CSD values; stays on this machine)")
    ap.add_argument("--join", choices=["family", "framework"], default="family",
                    help="framework: the run on release_ext/by_framework.py's tables (a refcode reads as a framework)")
    a = ap.parse_args()
    global JOIN
    JOIN = a.join
    a.out.mkdir(parents=True, exist_ok=True)
    a.tables.mkdir(parents=True, exist_ok=True)

    csd, c19, c25 = load(a.csv_dir)
    pairs = csd.merge(c19, on="refcode", how="outer").merge(c25, on="refcode", how="outer")
    pairs.to_csv(a.tables / "local_only_pairs.csv", index=False)  # per-refcode CSD values: stays on this machine
    p19 = pairs.dropna(subset=["pld_csd", "pld_core2019"])
    p25 = pairs.dropna(subset=["pld_csd", "pld_core2025"])
    pcc = pairs.dropna(subset=["pld_core2019", "pld_core2025"])
    b19, b25 = binned(p19.pld_csd, p19.pld_core2019), binned(p25.pld_csd, p25.pld_core2025)
    bcc = binned(pcc.pld_core2019, pcc.pld_core2025)
    s19, s25 = summary(p19.pld_csd, p19.pld_core2019), summary(p25.pld_csd, p25.pld_core2025)
    scc = summary(pcc.pld_core2019, pcc.pld_core2025)

    check = None
    if a.pore_check.exists():
        pc = pd.read_csv(a.pore_check).dropna(subset=["pld_asis", "pld_noguest", "pld_core2019"])
        check = pc.groupby("stratum").apply(lambda s: pd.Series({
            "n": len(s), "csd_pld": s.pld_csd.median(),
            "gap_asis": (s.pld_core2019 - s.pld_asis).median(),
            "gap_noguest": (s.pld_core2019 - s.pld_noguest).median()}), include_groups=False)

    x = np.arange(len(LABELS))
    fig, axes = plt.subplots(1, 2, figsize=(style.DOUBLE, 2.7), constrained_layout=True, gridspec_kw=dict(width_ratios=[2, 1]))
    ax = axes[0]
    for b, col, dx, lab, s in ((b19, C19, -0.12, "CoRE 2019", s19), (b25, C25, 0.12, "CoRE 2025", s25)):
        ok = b.n >= 10
        ax.errorbar(x[ok] + dx, b["median"][ok], yerr=[(b["median"] - b.q25)[ok], (b.q75 - b["median"])[ok]],
                    fmt="o-", color=col, ms=3.5, lw=1, capsize=2,
                    label=f"{lab} minus CSD (n = {s['n']:,}, ρ = {s['rho']:.2f})")
    for b, col, y in ((b19, C19, -1.15), (b25, C25, -1.55)):  # refcodes per bin, one row per CoRE version
        for i, n in enumerate(b.n):
            ax.text(i, y, f"{n:,}", ha="center", fontsize=6.5, color=col)
    ax.text(-0.6, -1.35, "n:", ha="right", va="center", fontsize=6.5, color=C_DARK)
    if check is not None and "gap" in check.index:
        g = check.loc["gap"]
        xi = LABELS.index(pd.cut([g.csd_pld], BINS, labels=LABELS, right=False)[0])
        ax.annotate("", xy=(xi + 0.32, g.gap_noguest), xytext=(xi + 0.32, g.gap_asis),
                    arrowprops=dict(arrowstyle="->", color=C_CHK, lw=1))
        ax.plot([xi + 0.32] * 2, [g.gap_asis, g.gap_noguest], "s", color=C_CHK, ms=3.5,
                label=f"CSD pore check, {int(g.n)} structures: guests removed")
    ax.axhline(0, color=C_MID, lw=0.6, ls="--")
    centres = np.array([0.5, 1.5, 2.5])  # CoRE keeps only PLD >= 2.4 Å, so the gap can't be below 2.4 - CSD PLD
    ax.plot(x[:3], np.clip(CORE_FLOOR - centres, 0, None), ls=":", color=C_MID, lw=1,
            label=f"smallest gap allowed by CoRE's {CORE_FLOOR} Å cut-off")
    ax.set_xticks(x, LABELS)
    ax.set_ylim(-1.8, 5); ax.set_yticks(range(0, 6))
    ax.set(xlabel="CSD PLD (Å)", ylabel="CoRE minus CSD PLD (Å)")
    ax.set_title("(a) CoRE vs CSD, same framework" if JOIN == "framework" else "(a) CoRE vs CSD, same refcode", loc="left")
    ax.legend(loc="upper right", fontsize=6.5, frameon=False)

    ax = axes[1]
    ok = bcc.n >= 10
    ax.errorbar(x[ok], bcc["median"][ok], yerr=[(bcc["median"] - bcc.q25)[ok], (bcc.q75 - bcc["median"])[ok]],
                fmt="o-", color=C_DARK, ms=3.5, lw=1, capsize=2,
                label=f"n = {scc['n']:,}, ρ = {scc['rho']:.2f}")
    ax.axhline(0, color=C_MID, lw=0.6, ls="--")
    ax.set_xticks(x, LABELS)
    ax.set_ylim(-1.8, 5); ax.set_yticks(range(0, 6))
    ax.set(xlabel="CoRE 2019 PLD (Å)", ylabel="PLD difference (Å)")
    ax.set_title("(b) Control: CoRE 2025 vs CoRE 2019", loc="left")
    ax.legend(loc="upper right", fontsize=6.5, frameon=False)
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(color=C_GRID, lw=0.5, axis="y")
        ax.set_axisbelow(True)
    style.save(fig, a.out, "pld_gap")

    def table(name, b):
        rows = [f"### {name}", "", "| PLD bin (Å) | n | median gap (Å) | IQR (Å) | share larger |", "|---|---|---|---|---|"]
        rows += [f"| {lab} | {int(r.n)} | {r['median']:.2f} | {r.q25:.2f} to {r.q75:.2f} | {r.larger:.0%} |"
                 for lab, r in b.iterrows() if r.n]
        return rows + [""]

    lines = ["# Supporting Information figure (PLD gap) numbers (binned only; no per-refcode CSD values)", "",
             "| Pair | shared refcodes | Spearman ρ | median gap (Å) | share where the first is larger |",
             "|---|---|---|---|---|"]
    for name, s in (("CoRE 2019 vs CSD", s19), ("CoRE 2025 vs CSD", s25), ("CoRE 2025 vs CoRE 2019", scc)):
        lines.append(f"| {name} | {s['n']:,} | {s['rho']:.3f} | {s['median']:+.2f} | {s['larger']:.0%} |")
    lines += [""] + table("CoRE 2019 minus CSD, by CSD PLD", b19) + table("CoRE 2025 minus CSD, by CSD PLD", b25)
    lines += table("CoRE 2025 minus CoRE 2019, by CoRE 2019 PLD", bcc)
    if check is not None:
        lines += ["### CSD pore check (medians per stratum)", "", "| stratum | n | CSD PLD | gap as deposited | gap, guests removed |",
                  "|---|---|---|---|---|"]
        lines += [f"| {k} | {int(r.n)} | {r.csd_pld:.2f} | {r.gap_asis:+.2f} | {r.gap_noguest:+.2f} |" for k, r in check.iterrows()]
        lines.append("")
    small = b19.loc[["<1", "1–2"]]
    lines += ["## Caption draft", "",
              f"CoRE minus CSD pore-limiting diameter for the same refcode, binned by the CSD value (median and "
              f"interquartile range). CoRE is larger for {s19['larger']:.0%} of {s19['n']:,} refcodes shared with CoRE 2019 "
              f"(median {s19['median']:+.1f} Å, Spearman ρ = {s19['rho']:.2f}); the gap is largest where CSD reports "
              f"pores under 2 Å, partly because CoRE keeps only structures with PLD of at least {CORE_FLOOR} Å (dotted line). CSD values come from the CSD pore analyser on the deposited structures, CoRE values from "
              f"Zeo++ on solvent-removed structures. The two CoRE versions agree (b; ρ = {scc['rho']:.2f}), so the gap "
              f"comes from the CSD side."
              + (f" Removing guest molecules from {int(check.loc['gap'].n)} of these CSD structures moves the median gap from "
                 f"{check.loc['gap'].gap_asis:+.1f} to {check.loc['gap'].gap_noguest:+.1f} Å (squares)." if check is not None and "gap" in check.index else "")]
    (a.out / "pld_gap_numbers.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nWrote {a.out}/pld_gap.pdf, pld_gap.tiff, pld_gap.png, pld_gap_numbers.md "
          f"({a.tables}/local_only_pairs.csv stays on this machine)")


if __name__ == "__main__":
    main()
