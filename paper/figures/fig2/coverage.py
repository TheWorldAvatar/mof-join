"""Which kinds of data the sources hold for the same framework: the tables behind Figure 2b.

Run from the top folder:
    CSV_DIR=results/inputs_release_20261118_by_framework
    ~/.venvs/mof/bin/python figures/fig2/coverage.py --csv-dir "$CSV_DIR"

Experimental MOFs are counted as CSD refcode families (the first 6 letters of the refcode, so all
redeterminations of one compound count once). Each family gets the data types the sources hold for it:
three measured (thermal decomposition temperature, water stability label, synthesis conditions) and
three computed (DFT properties, simulated gas uptake, ML-predicted stability). The UpSet plot counts
families per combination of types. A combination is "join only" when no single source holds all of
its types, so it exists only because the sources are linked by refcode.

Computed pore geometry is left out of the plot because nearly every family has it; the
numbers file gives the share.

Only public sources are read (no CSD table), so all outputs can be shared.
Writes coverage_numbers.md next to this script, the tables coverage_families.csv (one row per family) and
coverage_sources.csv to results/coverage/ (coverage_grid.py reads them), and the UpSet plot coverage_upset to
figures/variants/. Replot without reloading the tables: --from-families results/coverage/coverage_families.csv
"""
import argparse, re
from pathlib import Path

import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import sys; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import style  # Arial/Helvetica, 7-8 pt text, RSC column widths (figures/style.py)
from matplotlib.patches import Patch

HERE = Path(__file__).resolve().parent
STACK = HERE.parents[1]
REFCODE = re.compile(r"^[A-Z]{6}([0-9]{2})?$")

# Data types, top to bottom in the figure: (key, label, measured?)
TYPES = [
    ("thermal", "Thermal decomposition T", True),
    ("water", "Water stability label", True),
    ("synthesis", "Synthesis conditions", True),
    ("dft", "DFT properties", False),
    ("sim_ads", "Simulated gas uptake", False),
    ("pred_stab", "ML-predicted stability", False),
]
C_JOIN, C_ONE, C_MEAS, C_COMP = "#009E73", "#BBBBBB", "#E69F00", "#56B4E9"
C_DARK, C_MID, C_LIGHT, C_GRID = "#2D2D2D", "#7A7A7A", "#DDDDDD", "#E5E5E5"


def family(s):
    """Refcode family (first 6 letters), or NaN when the value is not a CSD refcode."""
    s = s.astype(str).str.strip().str.upper()
    return s.where(s.str.match(REFCODE)).str[:6]


def has(df, cols):
    return df[cols].notna().any(axis=1)


def load(csv_dir):
    """One row per (source, family, data type). Also returns which types each source can supply."""
    rows, supplies = [], {}

    def add(source, dtype, fam):
        supplies.setdefault(source, set()).add(dtype)
        rows.append(pd.DataFrame({"source": source, "dtype": dtype, "family": fam.dropna().unique()}))

    t = pd.read_csv(csv_dir / "full_TSD_data_edited.csv", low_memory=False,
                    usecols=["refcode", "assigned_T_decomp (°C)", "ANN_predicted_T_decomp (°C)", "Df (Å)"])
    t["fam"] = family(t.refcode)
    add("MOFSimplify", "thermal", t.fam[t["assigned_T_decomp (°C)"].notna()])
    add("MOFSimplify", "pred_stab", t.fam[t["ANN_predicted_T_decomp (°C)"].notna()])
    add("MOFSimplify", "pore", t.fam[t["Df (Å)"].notna()])

    w = pd.read_csv(csv_dir / "labels_WS24s_edited.csv")
    label = next(c for c in w.columns if c.startswith("Burtch label"))
    w["fam"] = family(w.refcode)
    add("WS24", "water", w.fam[w[label].notna()])

    s = pd.read_csv(csv_dir / "SynMOF_A_cleaned_output.csv")
    s["fam"] = family(s.csd_refcode)
    add("SynMOF", "synthesis", s.fam[has(s, ["temperature_Celsius", "time_h", "Yield_Percent"])])

    q = pd.read_csv(csv_dir / "qmoffinal.csv", usecols=["name", "csdrefcode", "outputs.pbe.bandgap", "info.pld"],
                    low_memory=False)
    # The csdrefcode column lost the numeric suffix on ~1,200 rows; the structure name keeps it.
    q["fam"] = family(q.name.astype(str).str.extract(r"^([A-Za-z]{6}[0-9]{0,2})(?:_|$)")[0]).fillna(family(q.csdrefcode))
    add("QMOF", "dft", q.fam[q["outputs.pbe.bandgap"].notna()])
    add("QMOF", "pore", q.fam[q["info.pld"].notna()])

    cols = pd.read_csv(csv_dir / "arc_mof_exp_final.csv", nrows=0).columns
    uptake = [c for c in cols if c.endswith("_uptake") or "working_capacity" in c]
    a = pd.read_csv(csv_dir / "arc_mof_exp_final.csv", usecols=["Name", "Experimental", "Df"] + uptake, low_memory=False)
    a = a[a.Experimental.astype(str).str.upper().isin(["TRUE", "T", "1"])]
    # (?:_|$): files named after a paper (DB12-ncomms7350-s2_clean) are not refcodes
    a["fam"] = family(a.Name.astype(str).str.extract(r"^DB1[24]-([A-Za-z]{6}[0-9]{0,2})(?:_|$)")[0])
    add("ARC-MOF", "sim_ads", a.fam[has(a, uptake)])
    add("ARC-MOF", "pore", a.fam[a.Df.notna()])

    c25 = pd.read_csv(csv_dir / "CR_CoRE_MOF_2025_merged_output2.csv", low_memory=False,
                      usecols=["csd_refcode", "PLD (Å)", "Thermal_stability", "Solvent_stability", "Water_stability"])
    c25["fam"] = family(c25.csd_refcode)
    add("CoRE 2025", "pred_stab", c25.fam[has(c25, ["Thermal_stability", "Solvent_stability", "Water_stability"])])
    add("CoRE 2025", "pore", c25.fam[c25["PLD (Å)"].notna()])

    c19 = pd.read_csv(csv_dir / "core2019final2.csv", usecols=["csd_refcode", "PLD"], low_memory=False)
    c19["fam"] = family(c19.csd_refcode)
    add("CoRE 2019", "pore", c19.fam[c19.PLD.notna()])

    # Bio-MOF's computed biocompatibility label: not in the UpSet plot, shown in the pair grid (fig3_grid.py)
    b = pd.read_csv(csv_dir / "bio_final.csv", usecols=["Refcode", "pore_limiting_diameter", "Biocompatibility"])
    b["fam"] = family(b.Refcode)
    add("Bio-MOF", "biocompat", b.fam[b.Biocompatibility.notna()])
    add("Bio-MOF", "pore", b.fam[b.pore_limiting_diameter.notna()])

    long = pd.concat(rows, ignore_index=True)
    fams = pd.crosstab(long.family, long.dtype).astype(bool)
    srcs = long.groupby("family").source.apply(lambda x: ";".join(sorted(set(x))))
    fams = fams.join(srcs.rename("sources"))
    supplies = pd.Series({k: ";".join(sorted(v)) for k, v in supplies.items()}, name="types")
    return fams, supplies, long


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv-dir", type=Path, help="folder of the exported tables")
    ap.add_argument("--from-families", type=Path, help="replot from a saved coverage_families.csv instead")
    ap.add_argument("--min-size", type=int, default=50, help="smallest combination shown (families)")
    ap.add_argument("--out", default=HERE, type=Path, help="folder for coverage_numbers.md")
    ap.add_argument("--tables", default=STACK / "results/coverage", type=Path, help="folder for the per-family tables")
    ap.add_argument("--figures", default=HERE.parent / "variants", type=Path, help="folder for the UpSet plot")
    a = ap.parse_args()
    if not (a.csv_dir or a.from_families):
        ap.error("give --csv-dir (or --from-families)")
    for d in (a.out, a.tables, a.figures):
        d.mkdir(parents=True, exist_ok=True)
    keys = [k for k, _, _ in TYPES]

    if a.from_families:
        fams = pd.read_csv(a.from_families, index_col="family")
        supplies = pd.read_csv(a.from_families.with_name("coverage_sources.csv"), index_col=0).types
    else:
        fams, supplies, _ = load(a.csv_dir)
        supplies.rename_axis("source").to_csv(a.tables / "coverage_sources.csv")
    for k in keys + ["pore"]:
        fams[k] = fams[k].fillna(False).astype(bool) if k in fams else False
    supplies = {s: set(t.split(";")) for s, t in supplies.items()}

    fams = fams.drop(columns="in_mofology", errors="ignore")  # older families files carry it
    fams.to_csv(a.tables / "coverage_families.csv")

    plotted = fams[fams[keys].any(axis=1)].copy()
    plotted["combo"] = plotted[keys].apply(lambda r: tuple(k for k in keys if r[k]), axis=1)
    combos = plotted.groupby("combo").agg(n=("combo", "size")).sort_values("n", ascending=False)
    combos["join_only"] = [not any(set(c) <= t for t in supplies.values()) for c in combos.index]
    combos["n_types"] = [len(c) for c in combos.index]
    shown = combos[combos.n >= a.min_size]

    # ---- figure at print size (RSC double column, golden-ratio height): set sizes (left),
    # combination bars (top), membership matrix (bottom) ----
    nt, nc = len(keys), len(shown)
    W = style.DOUBLE
    fig = plt.figure(figsize=(W, W / style.GOLDEN))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.0, 4.1], height_ratios=[1.45, 1], hspace=0.03, wspace=0.02,
                          left=1.42 / W, right=0.995, top=0.985, bottom=0.085)
    ax_bar, ax_mat = fig.add_subplot(gs[0, 1]), fig.add_subplot(gs[1, 1])
    ax_set = fig.add_subplot(gs[1, 0], sharey=ax_mat)
    x = np.arange(nc)

    colors = [C_JOIN if j else C_ONE for j in shown.join_only]
    ax_bar.bar(x, shown.n, color=colors, width=0.7)
    for xi, n in zip(x, shown.n):
        ax_bar.text(xi, n * 1.12, f"{n:,}", ha="center", va="bottom", fontsize=6, rotation=90, color=C_DARK)
    ax_bar.set_yscale("log")
    ax_bar.set_ylim(10, shown.n.max() * 8)
    ax_bar.set_xlim(-0.6, nc - 0.4)
    ax_bar.set_xticks([])
    ax_bar.set_ylabel("Refcode families")
    ax_bar.spines[["top", "right", "bottom"]].set_visible(False)
    ax_bar.grid(color=C_GRID, lw=0.5, axis="y"); ax_bar.set_axisbelow(True)
    ax_bar.legend(handles=[Patch(color=C_JOIN, label="join only: no single source has all of these types"),
                           Patch(color=C_ONE, label="one source has all of these types"),
                           Patch(color=C_MEAS, alpha=0.6, label="measured type"),
                           Patch(color=C_COMP, alpha=0.6, label="computed type")],
                  loc="upper right", frameon=False, handlelength=1.4)

    y = np.arange(nt)[::-1]  # first type on top
    for yi, (_, _, meas) in zip(y, TYPES):
        ax_mat.axhspan(yi - 0.5, yi + 0.5, color=C_MEAS if meas else C_COMP, alpha=0.12, lw=0)
    for xi, combo in enumerate(shown.index):
        on = [yi for yi, k in zip(y, keys) if k in combo]
        ax_mat.scatter([xi] * nt, y, s=14, color=C_LIGHT, zorder=2, lw=0)
        ax_mat.scatter([xi] * len(on), on, s=14, color=C_DARK, zorder=3, lw=0)
        if len(on) > 1:
            ax_mat.plot([xi, xi], [min(on), max(on)], color=C_DARK, lw=1, zorder=2)
    ax_mat.set_xlim(-0.6, nc - 0.4)
    ax_mat.set_ylim(-0.5, nt - 0.5)
    ax_mat.axis("off")

    sizes = [int(fams[k].sum()) for k in keys]
    src_of = {k: ", ".join(s for s, t in supplies.items() if k in t) for k in keys}
    ax_set.barh(y, sizes, color=[C_MEAS if m else C_COMP for _, _, m in TYPES], height=0.55)
    for yi, n, (k, lab, meas) in zip(y, sizes, TYPES):
        ax_set.text(n * 1.15, yi + 0.05, f"{n:,}", ha="right", va="center", fontsize=6, color=C_DARK)
        ax_set.text(-0.03, yi, f"{lab}\n({src_of[k]})", transform=ax_set.get_yaxis_transform(),
                    ha="right", va="center", fontsize=7, color=C_DARK, linespacing=1.15)
    ax_set.set_xscale("log")
    ax_set.set_xlim(1e6, 50)
    ax_set.set_yticks([])
    ax_set.spines[["top", "left", "right"]].set_visible(False)
    ax_set.set_xlabel("Families with this type", fontsize=7)
    ax_set.tick_params(axis="x", labelsize=6)
    ax_set.set_xticks([1e2, 1e4]); ax_set.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())  # two ticks, no clutter
    style.save(fig, a.figures, "coverage_upset")

    # ---- numbers and caption ----
    meas = [k for k, _, m in TYPES if m]
    any_meas = plotted[plotted[meas].any(axis=1)]
    join_fams = plotted[plotted.combo.map(combos.join_only)]
    meas_join = any_meas[any_meas.combo.map(combos.join_only)]
    pair = lambda *ks: int(plotted[list(ks)].all(axis=1).sum())
    head = {
        "families with at least one of the six types": len(plotted),
        "... with a measured type": len(any_meas),
        "... whose types come from two or more sources (join only)": len(join_fams),
        "families with measured data whose types need two or more sources": len(meas_join),
        "thermal and water stability both measured": pair("thermal", "water"),
        "thermal stability measured and synthesis conditions": pair("thermal", "synthesis"),
        "water stability measured and synthesis conditions": pair("water", "synthesis"),
        "all three measured types": pair(*meas),
        "measured stability (thermal or water) and DFT properties": int((plotted[["thermal", "water"]].any(axis=1) & plotted.dft).sum()),
        "plotted families that also have computed pore geometry": int(plotted.pore.sum()),
    }
    lines = ["# Coverage numbers (refcode families)", "", "| Count | Families |", "|---|---|"]
    lines += [f"| {k} | {v:,} |" for k, v in head.items()]
    lines += ["", "## Data types", "", "| Type | Measured? | Families | Sources |", "|---|---|---|---|"]
    lines += [f"| {lab} | {'yes' if m else 'no'} | {n:,} | {src_of[k]} |" for (k, lab, m), n in zip(TYPES, sizes)]
    lines += ["", "## Combinations (all, largest first)", "",
              "| Types | Families | Join only |", "|---|---|---|"]
    for c, r in combos.iterrows():
        lines.append(f"| {' + '.join(c)} | {r.n:,} | {'yes' if r.join_only else 'no'} |")
    pct = lambda n, d: f"{n / d:.0%}"
    cap = (f"Experimental MOFs counted as Cambridge Structural Database (CSD) refcode families, by the data types the "
           f"sources hold for them (left: families per type and the sources that supply it). Bars count families per "
           f"combination of types (log scale; combinations with at least {a.min_size} families). Green combinations exist "
           f"only because the sources are linked by refcode: no single source holds all of their types. "
           f"{len(join_fams):,} of {len(plotted):,} families ({pct(len(join_fams), len(plotted))}) are in such a combination, "
           f"including {len(meas_join):,} of the {len(any_meas):,} families with measured data. For example, "
           f"{head['thermal and water stability both measured']:,} families have both thermal and water stability measured, "
           f"and {head['measured stability (thermal or water) and DFT properties']:,} with measured stability also have DFT "
           f"properties. {pct(int(plotted.pore.sum()), len(plotted))} of the families also "
           f"have computed pore geometry (not shown).")
    lines += ["", "## Caption draft", "", cap, ""]
    (a.out / "coverage_numbers.md").write_text("\n".join(lines))
    print("\n".join(lines[: 6 + len(head)]))
    print("\n" + cap)
    print(f"\nWrote {a.out}/coverage_numbers.md, {a.tables}/coverage_families.csv and coverage_sources.csv, "
          f"{a.figures}/coverage_upset (.pdf, .tiff, .png)")


if __name__ == "__main__":
    main()
