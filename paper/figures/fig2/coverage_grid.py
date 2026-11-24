"""How many refcode families have both of two kinds of data: the numbers behind Figure 2b.

Run from the top folder after coverage.py, which writes results/coverage/coverage_families.csv and
coverage_sources.csv:
    ~/.venvs/mof/bin/python figures/fig2/coverage_grid.py

Experimental MOFs are counted as CSD refcode families (first 6 letters of the refcode), as in coverage.py. Each square
counts the families that have both data types, the row's and the column's; a square on the diagonal counts the
families with that one type. Colour is the count on a log scale. A square is outlined when one source holds both
of its types; every other square off the diagonal exists only because the sources are linked by refcode.

Reads only those two public tables, so all outputs can be shared. Writes coverage_grid_numbers.md next to this
script (figures/fig4/fig4.py draws panel (b) from it) and the standalone grid coverage_grid to
figures/variants/.
"""
import argparse
from pathlib import Path

import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
import sys; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import style  # Arial/Helvetica, 7-8 pt text, RSC column widths (figures/style.py)

HERE = Path(__file__).resolve().parent
STACK = HERE.parents[1]

# Data types, top to bottom and left to right: (key, label, measured?)
TYPES = [
    ("thermal", "Thermal decomposition T", True),
    ("water", "Water stability label", True),
    ("synthesis", "Synthesis conditions", True),
    ("dft", "DFT properties", False),
    ("sim_ads", "Simulated gas uptake", False),
    ("pred_stab", "ML-predicted stability", False),
    ("biocompat", "Biocompatibility label", False),
]
C_DARK, C_MID, C_LINE = "#2D2D2D", "#7A7A7A", "#2D2D2D"


def ink(rgba):
    """Dark text on light squares, white on dark ones."""
    return C_DARK if 0.2126 * rgba[0] + 0.7152 * rgba[1] + 0.0722 * rgba[2] > 0.45 else "white"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--families", type=Path, default=STACK / "results/coverage/coverage_families.csv")
    ap.add_argument("--out", type=Path, default=HERE, help="folder for coverage_grid_numbers.md")
    ap.add_argument("--figures", type=Path, default=HERE.parent / "variants", help="folder for the standalone grid")
    ap.add_argument("--name", default="coverage_grid")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    a.figures.mkdir(parents=True, exist_ok=True)

    fams = pd.read_csv(a.families, index_col="family")
    supplies = pd.read_csv(a.families.with_name("coverage_sources.csv"), index_col=0).types
    supplies = {s: set(t.split(";")) for s, t in supplies.items()}
    types = [t for t in TYPES if t[0] in fams]  # biocompat only once coverage.py has read Bio-MOF
    keys = [k for k, _, _ in types]
    for k in keys:
        fams[k] = fams[k].eq(True)  # missing = no data
    k_n = len(keys)
    n_meas = sum(m for _, _, m in types)
    X = fams[keys].to_numpy(dtype=int)
    both = X.T @ X  # both[i, j] = families with type i and type j; diagonal = families with type i
    one_source = {(i, j): [s for s, t in supplies.items() if {keys[i], keys[j]} <= t]
                  for i in range(k_n) for j in range(i)}

    W = style.SINGLE
    fig = plt.figure(figsize=(W, W * 0.86))
    ax = fig.add_axes([0.37, 0.25, 0.62, 0.74])
    cmap = plt.get_cmap("viridis")  # no blue scales
    norm = LogNorm(vmin=10, vmax=both.max())
    gap = 0.06  # surface gap between squares
    for i in range(k_n):
        for j in range(i + 1):
            n = both[i, j]
            y = k_n - 1 - i
            rgba = cmap(norm(max(n, 10))) if n else (0.93, 0.93, 0.93, 1)
            ax.add_patch(plt.Rectangle((j + gap / 2, y + gap / 2), 1 - gap, 1 - gap, color=rgba, lw=0))
            if i != j and one_source[(i, j)]:
                ax.add_patch(plt.Rectangle((j + gap / 2 + 0.03, y + gap / 2 + 0.03), 1 - gap - 0.06, 1 - gap - 0.06,
                                           fill=False, ec=ink(rgba), lw=0.9, ls=(0, (2, 1.2))))
            ax.text(j + 0.5, y + 0.5, f"{n:,}", ha="center", va="center", fontsize=6.3 if n < 10000 else 5.8,
                    color=ink(rgba), weight="bold" if i == j else "normal")
    # measured | computed blocks
    ax.plot([n_meas, n_meas], [0, k_n - n_meas], color=C_LINE, lw=0.8)
    ax.plot([0, n_meas], [k_n - n_meas, k_n - n_meas], color=C_LINE, lw=0.8)
    for i, (k, lab, meas) in enumerate(types):
        ax.text(-0.12, k_n - 1 - i + 0.5, lab, ha="right", va="center", fontsize=7, color=C_DARK)
        ax.text(i + 0.55, -0.15, lab, ha="right", va="top", fontsize=7, color=C_DARK, rotation=45, rotation_mode="anchor")
    ax.text(n_meas / 2, k_n + 0.05, "measured", ha="center", va="bottom", fontsize=7, color=C_MID, style="italic")
    ax.text(n_meas + (k_n - n_meas) / 2, k_n - n_meas + 0.05, "computed", ha="center", va="bottom", fontsize=7,
            color=C_MID, style="italic")
    key = ["Diagonal: families with that type", "Other squares: families with both",
           "Dashed: one source holds both", "All others: only by joining sources"]
    for n_line, line in enumerate(key):  # in the empty upper triangle, each line clear of the diagonal
        ax.text(k_n, k_n - 0.2 - 0.36 * n_line, line, ha="right", va="center", fontsize=6.2, color=C_MID)
    ax.set_xlim(0, k_n); ax.set_ylim(0, k_n + 0.4)
    ax.set_aspect("equal"); ax.axis("off")
    style.save(fig, a.figures, a.name)

    # numbers file: every square, plus the counts the caption uses
    rows = ["# Coverage grid numbers (Figure 2b; refcode families, public tables only)", "",
            "| Row | Column | Families with both | One source holds both |", "|---|---|---|---|"]
    for i in range(k_n):
        for j in range(i + 1):
            src = "(diagonal)" if i == j else (", ".join(one_source[(i, j)]) or "no, join only")
            rows.append(f"| {types[i][1]} | {types[j][1]} | {both[i, j]:,} | {src} |")
    meas_keys = [k for k, _, m in types if m]
    comp_keys = [k for k, _, m in types if not m]
    any6 = fams[keys].any(axis=1)
    m = fams[meas_keys].any(axis=1)
    rows += ["", "| Count | Families |", "|---|---|",
             f"| families with at least one type | {int(any6.sum()):,} |",
             f"| ... with a measured type | {int(m.sum()):,} |",
             f"| ... with a measured and a computed type | {int((m & fams[comp_keys].any(axis=1)).sum()):,} |",
             f"| ... with all three measured types | {int(fams[meas_keys].all(axis=1).sum()):,} |"]
    (a.out / f"{a.name}_numbers.md").write_text("\n".join(rows) + "\n")
    print("\n".join(rows))


if __name__ == "__main__":
    main()
