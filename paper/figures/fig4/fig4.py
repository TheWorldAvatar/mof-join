"""Figure 4 of the paper: (a) one framework traced across the sources, (b) agreement between sources on pore size.

Run from the top folder, after fig2.py (writes figures/fig2/trace_HEBJAB.csv) and agreement.py (in this
folder, writes agreement_numbers.md):
    python3 figures/fig4/fig4.py
    python3 figures/fig4/fig4.py --with-lcd      # keep the largest cavity diameter rows in (a)
This file imports cmweather (for the coverage panel that fig2.py draws): install it once with
pip install cmweather

Both panels are drawn from files that hold public values or aggregates only, so this script needs no source tables
and its outputs can be shared:
  (a) trace_HEBJAB.csv from fig2.py: every value the public sources hold for refcode family HEBJAB, with the source
      record and how it was obtained (the CSD row gives only the number of entries), drawn by fig2.panel_trace;
  (b) agreement_numbers.md, table "Pore-limiting diameter (PLD)": Spearman rho and shared refcodes per pair of
      sources, paired by exact CSD refcode (agreement.py writes only correlations, medians and counts).
panel_coverage (frameworks with two kinds of data) stays in this file; fig2.py imports it for Figure 2b.
Writes fig4.{pdf,tiff,png} next to this script (double column, 17.1 cm) with style.save.
"""
import argparse, re
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, LogNorm
from matplotlib.patches import Rectangle
import cmweather  # noqa: F401, registers SpectralExtended with matplotlib
import sys; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import style  # Arial/Helvetica, text 7 pt or larger, RSC column widths (figures/style.py)

HERE = Path(__file__).resolve().parent
STACK = HERE.parents[1]
C_DARK, C_MID, C_NA = "#2D2D2D", "#7A7A7A", "#EEEEEE"  # all text dark; grey text only for counts too few to compare

# (a) sources, the four that computed PLD on CoRE MOF structures first so that they form one block
SOURCES = ["CoRE 2019", "CoRE 2025", "ARC-MOF", "MOFSimplify", "QMOF", "Bio-MOF", "CSD"]
CORE_BLOCK = 4
# (b) data types: (label in coverage_grid_numbers.md, label in the figure, measured?)
TYPES = [
    ("Thermal decomposition T", "Decomposition temperature", True),
    ("Water stability label", "Water stability", True),
    ("Synthesis conditions", "Synthesis conditions", True),
    ("DFT properties", "DFT properties", False),
    ("Simulated gas uptake", "Gas uptake", False),
    ("ML-predicted stability", "Predicted stability", False),
    ("Biocompatibility label", "Biocompatibility", False),
]


JOIN = "family"  # --join framework: the run on release_ext/by_framework.py's tables, where a refcode reads as a framework


def lab(text):
    """Figure text; in the framework-id run the pairs are frameworks, not refcodes."""
    if JOIN != "framework":
        return text
    for old, new in (("(exact CSD refcodes)", "(same framework)"), ("shared refcodes", "shared frameworks"),
                     ("refcodes with a value", "frameworks with a value")):
        text = text.replace(old, new)
    return text


def ink(rgba):
    """Dark text on light squares, white on dark ones."""
    return C_DARK if 0.2126 * rgba[0] + 0.7152 * rgba[1] + 0.0722 * rgba[2] > 0.45 else "white"


def md_rows(path, heading=None):
    """Rows of the first markdown table after `heading` (or the first table in the file), as lists of cells."""
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next(i for i, l in enumerate(lines) if l.strip().startswith(heading)) if heading else 0
    rows, seen = [], False
    for l in lines[start:]:
        if l.startswith("|"):
            seen = True
            cells = [c.strip() for c in l.strip().strip("|").split("|")]
            if not set(cells[0]) <= set("-: "):
                rows.append(cells)
        elif seen:
            break
    return rows[1:]  # drop the header row


def num(s):
    return float(re.sub(r"[^0-9.\-+]", "", s.replace("−", "-")))


def outline(ax, cells, **kw):
    """Draw the outer boundary of a set of unit cells given as (column, row-from-bottom)."""
    cells = set(cells)
    for x, y in cells:
        for dx, dy, seg in ((0, -1, ((x, x + 1), (y, y))), (0, 1, ((x, x + 1), (y + 1, y + 1))),
                            (-1, 0, ((x, x), (y, y + 1))), (1, 0, ((x + 1, x + 1), (y, y + 1)))):
            if (x + dx, y + dy) not in cells:
                ax.plot(*seg, solid_capstyle="projecting", **kw)


def panel_agreement(ax, pairs, own, min_n):
    k = len(SOURCES)
    cmap = plt.get_cmap("viridis")  # perceptually uniform; no blue scales
    gap = 0.05
    for i in range(k):
        for j in range(i + 1):
            a, b = SOURCES[j], SOURCES[i]
            # the diagonal is a source against itself: rho = 1 over all the refcodes it has a PLD for
            n, rho = (own[a], 1.0) if i == j else (pairs.get((a, b)) or pairs.get((b, a)) or (0, np.nan))
            y = k - 1 - i
            ok = n >= min_n and np.isfinite(rho)
            rgba = cmap(np.clip((rho - 0.3) / 0.7, 0, 1)) if ok else C_NA
            ax.add_patch(plt.Rectangle((j + gap / 2, y + gap / 2), 1 - gap, 1 - gap, color=rgba, lw=0))
            if ok:
                c = ink(rgba)
                ax.text(j + 0.5, y + 0.6, "1" if i == j else f"{rho:.2f}", ha="center", va="center", fontsize=7.5,
                        color=c, weight="bold")
                ax.text(j + 0.5, y + 0.27, f"{n:,}", ha="center", va="center", fontsize=7, color=c)
            else:
                ax.text(j + 0.5, y + 0.5, f"{n:,}", ha="center", va="center", fontsize=7, color=C_MID)
    # the four sources that computed PLD on CoRE MOF structures, and their pairs
    block = [(j, k - 1 - i) for i in range(CORE_BLOCK) for j in range(i + 1)]
    outline(ax, block, color=C_DARK, lw=1.3)
    ax.text(CORE_BLOCK + 0.12, k - CORE_BLOCK + 1, "computed on\nthe same CoRE\nMOF structures", ha="left", va="center",
            fontsize=7, color=C_DARK, linespacing=1.2)
    for i, s in enumerate(SOURCES):  # row labels on the left, column labels below, as in panel (b)
        ax.text(-0.12, k - 1 - i + 0.5, s, ha="right", va="center", fontsize=7, color=C_DARK)
        ax.text(i + 0.55, -0.15, s, ha="right", va="top", fontsize=7, color=C_DARK, rotation=40, rotation_mode="anchor")
    key = [lab("top, bold: Spearman ρ"), lab("bottom: shared refcodes"), f"grey squares: fewer than {min_n} shared"]
    for n_line, line in enumerate(key):  # in the empty upper triangle, as in panel (b)
        ax.text(k, k - 0.25 - 0.38 * n_line, line, ha="right", va="center", fontsize=7, color=C_DARK)
    ax.set_xlim(-0.05, k); ax.set_ylim(-0.05, k)
    ax.set_aspect("equal"); ax.axis("off")


def panel_coverage(ax, counts, single):
    k_n = len(TYPES)
    n_meas = sum(m for _, _, m in TYPES)
    # its own colour scale (counts, not correlations), so the two panels are not read on one scale: the cream-to-purple
    # half of cmweather's SpectralExtended; no blues
    cmap = LinearSegmentedColormap.from_list("counts", plt.get_cmap("SpectralExtended")(np.linspace(0.5, 0.97, 256)))
    vmax = max(counts.values())
    norm = LogNorm(vmin=10, vmax=vmax)
    gap = 0.05
    for i in range(k_n):
        for j in range(i + 1):
            n = counts.get((i, j), 0)
            y = k_n - 1 - i
            rgba = cmap(norm(max(n, 10))) if n else (0.93, 0.93, 0.93, 1)
            ax.add_patch(plt.Rectangle((j + gap / 2, y + gap / 2), 1 - gap, 1 - gap, color=rgba, lw=0))
            if (i, j) in single:
                ax.add_patch(plt.Rectangle((j + gap / 2 + 0.04, y + gap / 2 + 0.04), 1 - gap - 0.08, 1 - gap - 0.08,
                                           fill=False, ec=ink(rgba), lw=0.9, ls=(0, (2, 1.2))))
            ax.text(j + 0.5, y + 0.5, f"{n:,}", ha="center", va="center", fontsize=7,
                    color=ink(rgba), weight="bold" if i == j else "normal")
    ax.plot([n_meas, n_meas], [0, k_n - n_meas], color=C_DARK, lw=0.9)
    ax.plot([0, n_meas], [k_n - n_meas, k_n - n_meas], color=C_DARK, lw=0.9)
    for i, (_, lab, _) in enumerate(TYPES):
        ax.text(-0.48, k_n - 1 - i + 0.5, lab, ha="right", va="center", fontsize=7, color=C_DARK)
        ax.text(i + 0.55, -0.5, lab, ha="right", va="top", fontsize=7, color=C_DARK, rotation=40, rotation_mode="anchor")
    # measured and computed kinds as square brackets between the grid and its row and column labels
    line = dict(color=C_DARK, lw=0.8, clip_on=False, solid_joinstyle="miter")
    for lo, hi, word in [(0, n_meas, "measured"), (n_meas, k_n, "computed")]:
        y0, y1 = k_n - hi, k_n - lo  # rows run downwards
        ax.plot([-0.03, -0.1, -0.1, -0.03], [y0 + 0.06, y0 + 0.06, y1 - 0.06, y1 - 0.06], **line)
        ax.text(-0.27, (y0 + y1) / 2, word, rotation=90, ha="center", va="center", fontsize=7, color=C_DARK,
                style="italic")
        ax.plot([lo + 0.06, lo + 0.06, hi - 0.06, hi - 0.06], [-0.03, -0.1, -0.1, -0.03], **line)
        ax.text((lo + hi) / 2, -0.27, word, ha="center", va="center", fontsize=7, color=C_DARK, style="italic")
    key = ["bold (diagonal): frameworks with that data", "dashed: one database holds both",
           "outlined: measured and computed"]
    for n_line, line in enumerate(key):  # in the empty upper triangle, clear of the diagonal
        ax.text(k_n, k_n - 0.25 - 0.38 * n_line, line, ha="right", va="center", fontsize=7, color=C_DARK)
    ax.set_xlim(0, k_n); ax.set_ylim(0, k_n + 0.4)
    ax.set_aspect("equal"); ax.axis("off")


def read_agreement(path):
    """Spearman rho and shared refcodes per pair of sources, and the number of refcodes each source has a PLD for."""
    pairs = {}
    for r in md_rows(path, "### Pore-limiting diameter"):
        s1, s2 = (s.strip() for s in r[0].split(" vs "))
        pairs[(s1, s2)] = (int(num(r[1])), num(r[2]))
    try:
        own = {r[0]: int(num(r[1])) for r in md_rows(path, "### Refcodes with a value")}
    except StopIteration:
        sys.exit(f"{path} has no per-source table: rerun figures/fig4/agreement.py")
    missing = [s for s in SOURCES if not any(s in p for p in pairs) or s not in own]
    if missing:   # e.g. the open copy has no CSD or CoRE MOF 2025 pore values: their cells are drawn grey
        print(f"no pore-limiting diameters for {missing} in {path}: drawn as 'fewer than' cells")
        for s in missing:
            own.setdefault(s, 0)
    return pairs, own


def read_coverage(path):
    """Refcode families per pair of data types (lower triangle, row >= column), and the pairs one source holds alone."""
    idx = {lab: i for i, (lab, _, _) in enumerate(TYPES)}
    counts, single = {}, set()
    for r in md_rows(path):
        if r[0] in idx and r[1] in idx:
            i, j = sorted((idx[r[0]], idx[r[1]]), reverse=True)
            counts[(i, j)] = int(num(r[2]))
            if r[3] not in ("(diagonal)", "no, join only"):
                single.add((i, j))
    return counts, single


def place(ax, x0, y0, u, fig):
    """Position the axes so that one grid square is u inches and grid point (0, 0) sits at (x0, y0) inches."""
    W, H = fig.get_size_inches()
    (x1, x2), (y1, y2) = ax.get_xlim(), ax.get_ylim()
    ax.set_position([(x0 + x1 * u) / W, (y0 + y1 * u) / H, (x2 - x1) * u / W, (y2 - y1) * u / H])


# ------------------------------------------------------------------------------------------------------------------
# The current layout, the default (--layout new); helpers from fig2.py (cm canvas).
CORE_ORDER = ["CoRE 2019", "CoRE 2025", "ARC-MOF", "MOFSimplify", "QMOF"]   # order of equal PLD values in (a)
GCMC_LONG, GCMC_SHORT = "GCMC simulation, post-combustion conditions", "GCMC, post-combustion conditions"
VERSION = {"_clean": "Zeo++, all solvent removed", "_freeONLY": "Zeo++, free solvent removed"}  # CoRE MOF 2019 sets


def structure_version(r):
    """PLD rows of a CoRE MOF 2019 record, or of an ARC-MOF copy of a CoRE MOF 2019 file: name the set by the file name
    the table gives (_clean = all solvent removed, ASR; _freeONLY = free solvent removed, FSR). Other rows unchanged."""
    f = str(getattr(r, "file", "") or "")
    if r.property == "PLD" and (r.source.startswith("CoRE 2019") or r.source.startswith("ARC-MOF")):
        for suffix, text in VERSION.items():
            if re.search(re.escape(suffix) + r"(_|$)", f):
                return text
    return r.method


def value_num(s):
    m = re.search(r"-?\d+(\.\d+)?", str(s).replace("−", "-"))
    return float(m.group(0)) if m else np.nan


def order_trace(tr):
    """PLD rows by value, largest first, equal values in CORE_ORDER; the two CO2 uptakes larger first; others as given."""
    tr = tr.copy()
    tr["_g"] = pd.factorize(tr.property)[0]; tr["_p"] = np.arange(len(tr))
    tr["_k1"] = tr["_p"].astype(float); tr["_k2"] = 0
    pld, co = tr.property.eq("PLD"), tr.property.eq("CO2 uptake")
    tr.loc[pld | co, "_k1"] = -tr.loc[pld | co, "value"].map(value_num)
    tr.loc[pld, "_k2"] = tr.loc[pld, "source"].map(lambda s: next((k for k, p in enumerate(CORE_ORDER) if s.startswith(p)), 9))
    return tr.sort_values(["_g", "_k1", "_k2", "_p"], kind="stable").drop(columns=["_g", "_p", "_k1", "_k2"])


def make_figure_cm(tr, pairs, own, min_n, fam, out, name, f1, cells="one", panel_b="matrix", within=None):
    """Figure 4, current layout: (a) the trace table, each property once, grey band every second group, a square for
    measured or computed; (b) the matrix over the full width, coefficient and count on one line, staircase outline."""
    W = style.DOUBLE_CM
    XP, XS, XV, XD, XH, PITCH = 0.15, 3.55, 3.95, 6.95, 11.9, 0.36
    tr = order_trace(tr)
    pf, pa = f1.cm_canvas(5)
    fits = XH + f1.cm_text_width(pa, pa.text(0, 0, GCMC_LONG, fontsize=7)) <= W - 0.05
    plt.close(pf)
    method = lambda s: GCMC_SHORT if (s == GCMC_LONG and not fits) else s
    y_head = 0.62
    y0 = y_head + PITCH
    yb_title = y0 + len(tr) * PITCH + 0.5
    K = len(SOURCES)
    XL, X_CELL, RIGHT, CH = 3.4, 3.55, W - 0.15, 0.50
    CW = (RIGHT - X_CELL) / K
    yb0 = yb_title + 0.62 + (0.4 if cells == "one" else 0)   # room for the key line of --cells one
    H = yb0 + K * CH + 0.12 + 0.36 + 0.05
    if panel_b == "within":                               # --panel-b within: six rows
        H = yb_title + 0.62 + (K - 1) * CH + 0.12 + 0.36 + 0.05
    fig, ax = f1.cm_canvas(H)
    f1.cm_title(ax, 0, "a", f"One framework across the databases: {fam}")
    f1.cm_legend(ax, 0.17, [(f1.C_MEAS, "measured"), (f1.C_COMP, "computed")])
    for x, s in ((XP, "Property"), (XV, "Value"), (XD, "Database (record)"), (XH, "How the value was obtained")):
        ax.text(x, y_head + PITCH / 2, s, fontsize=7, weight="bold", va="center", color=C_DARK)
    ax.plot([0, W], [y0, y0], color=C_DARK, lw=0.6)
    y = y0
    for gi, prop in enumerate(dict.fromkeys(tr.property)):
        g = tr[tr.property.eq(prop)]
        if gi % 2 == 1:
            ax.add_patch(Rectangle((0, y), W, len(g) * PITCH, fc="#F4F4F4", ec="none", zorder=0))
        for k, r in enumerate(g.itertuples()):
            yc = y + PITCH / 2
            if k == 0:
                ax.text(XP, yc, f1.co2(f1.LONG.get(r.property, r.property)), fontsize=7, va="center", color=C_DARK)
            sq = 0.6 * PITCH
            ax.add_patch(Rectangle((XS, yc - sq / 2), 0.28, sq, fc=f1.C_MEAS if r.measured else f1.C_COMP, ec="none"))
            ax.text(XV, yc, r.value, fontsize=7, va="center", color=C_DARK)
            ax.text(XD, yc, r.source, fontsize=7, va="center", color=C_DARK)
            ax.text(XH, yc, method(structure_version(r)), fontsize=7, va="center", color=C_DARK)
            y += PITCH
        ax.plot([0, W], [y, y], color="#BDBDBD", lw=0.4)
    if panel_b == "within":
        f1.cm_title(ax, yb_title, "b", lab("Shared frameworks whose pore-limiting diameters agree within 0.5 Å (%)"))
        panel_b_within(ax, within, min_n, yb_title + 0.62, W)
        style.save(fig, out, name)
        return fig, ax
    f1.cm_title(ax, yb_title, "b", lab("Pore-limiting diameter for every pair of databases (exact CSD refcodes)"))
    if cells == "one":
        panel_b_one(ax, pairs, own, min_n, X_CELL, RIGHT, XL, CW, CH, yb0)
        style.save(fig, out, name)
        return fig, ax
    cmap = plt.get_cmap("viridis")
    g_ = 0.035
    xleft = lambda j: X_CELL + j * CW
    ytop = lambda i: yb0 + i * CH
    for i in range(K):
        for j in range(i + 1):
            a, b = SOURCES[j], SOURCES[i]
            n, rho = (own[a], 1.0) if i == j else (pairs.get((a, b)) or pairs.get((b, a)) or (0, np.nan))
            ok = n >= min_n and np.isfinite(rho)
            rgba = cmap(np.clip((rho - 0.3) / 0.7, 0, 1)) if ok else C_NA
            x0, y0_ = xleft(j), ytop(i)
            ax.add_patch(Rectangle((x0 + g_, y0_ + g_), CW - 2 * g_, CH - 2 * g_, fc=rgba, ec="none"))
            if ok:
                c = ink(rgba)
                ax.text(x0 + 0.44 * CW, y0_ + CH / 2, "1" if i == j else f"{rho:.2f}", fontsize=7, weight="bold",
                        ha="right", va="center", color=c)
                ax.text(x0 + 0.52 * CW, y0_ + CH / 2, f"{n:,}", fontsize=7, ha="left", va="center", color=c)
            else:
                ax.text(x0 + CW / 2, y0_ + CH / 2, f"{n:,}", fontsize=7, ha="center", va="center", color=C_MID)
    cells = {(j, i) for i in range(CORE_BLOCK) for j in range(i + 1)}      # staircase around the four
    for (j, i) in cells:
        x0, x1, y0_, y1 = xleft(j), xleft(j) + CW, ytop(i), ytop(i) + CH
        for (dj, di, seg) in ((0, -1, ([x0, x1], [y0_, y0_])), (0, 1, ([x0, x1], [y1, y1])),
                              (-1, 0, ([x0, x0], [y0_, y1])), (1, 0, ([x1, x1], [y0_, y1]))):
            if (j + dj, i + di) not in cells:
                ax.plot(*seg, color=C_DARK, lw=1.3, solid_capstyle="projecting")
    ax.text(xleft(CORE_BLOCK) + 0.12, ytop(CORE_BLOCK - 1) + CH / 2, "computed on the same CoRE MOF structures",
            fontsize=7, ha="left", va="center", color=C_DARK)
    for i, s in enumerate(SOURCES):
        ax.text(XL, ytop(i) + CH / 2, s, fontsize=7, ha="right", va="center", color=C_DARK)
        ax.text(xleft(i) + CW / 2, ytop(K - 1) + CH + 0.12, s, fontsize=7, ha="center", va="top", color=C_DARK)
    key = ["bold: Spearman ρ", lab("regular: shared refcodes"), f"grey: fewer than {min_n} shared"]
    for k, line in enumerate(key):
        ax.text(RIGHT, ytop(0) + 0.2 + 0.36 * k, line, fontsize=7, ha="right", va="center", color=C_DARK)
    style.save(fig, out, name)
    return fig, ax


def panel_b_one(ax, pairs, own, min_n, X_CELL, RIGHT, XL, CW, CH, yb0):
    """Panel b with one number per cell: Spearman rho below the diagonal (bold, viridis), shared
    refcodes above it (light grey), refcodes with a value on the diagonal (grey); a pair with fewer than min_n shared
    refcodes shows an en dash below the diagonal. One key line above the matrix; the four databases computed on the
    same CoRE MOF structures inside a square."""
    K = len(SOURCES)
    cmap = plt.get_cmap("viridis")
    g_ = 0.035
    xleft = lambda j: X_CELL + j * CW
    ytop = lambda i: yb0 + i * CH
    GREY_TXT = "#777777"
    yk = yb0 - 0.22                                          # the key line, between the title and the matrix
    ax.text(X_CELL, yk, "below the diagonal: Spearman ρ", fontsize=7, weight="bold", ha="left", va="center", color=C_DARK)
    ax.text(RIGHT, yk, lab("above the diagonal: shared refcodes;  diagonal: refcodes with a value"), fontsize=7, ha="right",
            va="center", color=C_DARK)
    for i in range(K):
        for j in range(K):
            a, b = SOURCES[j], SOURCES[i]
            x0, y0_ = xleft(j), ytop(i)
            if i == j:
                fc, s, kw = "#DADADA", f"{own[a]:,}", dict(color=C_DARK)
            else:
                n, rho = pairs.get((a, b)) or pairs.get((b, a)) or (0, np.nan)
                if i > j:                                    # below the diagonal: rho
                    ok = n >= min_n and np.isfinite(rho)
                    if ok:
                        fc = cmap(np.clip((rho - 0.3) / 0.7, 0, 1))
                        s, kw = f"{rho:.2f}", dict(color=ink(fc), weight="bold")
                    else:
                        fc, s, kw = "#F1F1F1", "\u2013", dict(color=GREY_TXT)
                else:                                        # above the diagonal: shared refcodes
                    fc, s = "#F7F7F7", f"{n:,}"
                    kw = dict(color=GREY_TXT if n < min_n else C_DARK)
            ax.add_patch(Rectangle((x0 + g_, y0_ + g_), CW - 2 * g_, CH - 2 * g_, fc=fc, ec="none"))
            ax.text(x0 + CW / 2, y0_ + CH / 2, s, fontsize=7, ha="center", va="center", **kw)
    x1, y1 = xleft(CORE_BLOCK), ytop(CORE_BLOCK)              # square around the first four rows and columns
    ax.add_patch(Rectangle((xleft(0), ytop(0)), x1 - xleft(0), y1 - ytop(0), fill=False, ec=C_DARK, lw=1.0, zorder=5))
    for i, s in enumerate(SOURCES):
        ax.text(XL, ytop(i) + CH / 2, s, fontsize=7, ha="right", va="center", color=C_DARK)
        ax.text(xleft(i) + CW / 2, ytop(K - 1) + CH + 0.12, s, fontsize=7, ha="center", va="top", color=C_DARK)


# ---- panel b as the share of pairs that agree within 0.5 A (--panel-b within, the PLD comparison
# is reported in angstrom); the "Within 0.5 A" column agreement.py already writes, no new statistic
WITHIN_ORDER = ["CoRE 2019", "ARC-MOF", "MOFSimplify", "CoRE 2025", "QMOF", "Bio-MOF", "CSD"]
WITHIN_NAMES = {"CoRE 2019": "CoRE MOF 2019", "CoRE 2025": "CoRE MOF 2025"}


def read_within(path):
    """{(source a, source b): (shared, percent within 0.5 A)} from the PLD table of agreement_numbers.md."""
    out = {}
    for r in md_rows(path, "### Pore-limiting diameter"):
        s1, s2 = (s.strip() for s in r[0].split(" vs "))
        out[(s1, s2)] = (int(num(r[1])), num(r[4]))
    return out


def panel_b_within(ax, within, min_n, y0, W):
    """Lower triangle, one integer percentage per cell (viridis 0..100), a dash on light grey under min_n shared."""
    K = len(WITHIN_ORDER)
    XL, X_CELL, RIGHT, CH = 3.4, 3.55, W - 0.15, 0.50
    CW = (RIGHT - X_CELL) / (K - 1)
    cmap = plt.get_cmap("viridis")
    g_ = 0.035
    xleft = lambda j: X_CELL + j * CW
    ytop = lambda i: y0 + (i - 1) * CH                      # rows start at the second database
    nm = lambda s: WITHIN_NAMES.get(s, s)
    get = lambda a, b: within.get((a, b)) or within.get((b, a)) or (0, np.nan)
    for i in range(1, K):
        for j in range(i):
            n, pct = get(WITHIN_ORDER[j], WITHIN_ORDER[i])
            x0, y0_ = xleft(j), ytop(i)
            if n >= min_n and np.isfinite(pct):
                fc = cmap(np.clip(pct / 100, 0, 1)); s, c = f"{pct:.0f}", ink(fc)
            else:
                fc, s, c = "#F1F1F1", "\u2013", "#777777"
            ax.add_patch(Rectangle((x0 + g_, y0_ + g_), CW - 2 * g_, CH - 2 * g_, fc=fc, ec="none"))
            ax.text(x0 + CW / 2, y0_ + CH / 2, s, fontsize=7, ha="center", va="center", color=c)
    for i in range(1, K):
        ax.text(XL, ytop(i) + CH / 2, nm(WITHIN_ORDER[i]), fontsize=7, ha="right", va="center", color=C_DARK)
    for j in range(K - 1):
        ax.text(xleft(j) + CW / 2, ytop(K - 1) + CH + 0.12, nm(WITHIN_ORDER[j]), fontsize=7, ha="center", va="top",
                color=C_DARK)
    unit = "frameworks" if JOIN == "framework" else "refcodes"
    ax.text(RIGHT, ytop(1) + CH / 2, f"\u2013 fewer than {min_n} shared {unit}", fontsize=7, ha="right", va="center",
            color=C_DARK)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trace", type=Path, default=HERE.parent / "fig2" / "trace_HEBJAB.csv")
    ap.add_argument("--agreement", type=Path, default=HERE / "agreement_numbers.md")
    ap.add_argument("--with-lcd", action="store_true", help="keep the largest cavity diameter rows in panel (a)")
    ap.add_argument("--min-n", type=int, default=100, help="smallest number of shared refcodes for a coloured cell")
    ap.add_argument("--square", type=float, default=0.36, help="grid square in inches (Figure 2b uses 0.36 too)")
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--name", default="fig4")
    ap.add_argument("--cells", choices=["one", "both"], default="one",
                    help="panel b, new layout: one number per cell (default; rho below, shared refcodes above the diagonal) "
                         "or both numbers in each cell of the lower triangle")
    ap.add_argument("--panel-b", choices=["matrix", "within"], default="matrix",
                    help="panel b, new layout: the matrix (default) or, per pair, the share agreeing within 0.5 Å")
    ap.add_argument("--layout", choices=["new", "old"], default="new",
                    help="new: the current layout (default); old: the earlier layout")
    ap.add_argument("--join", choices=["family", "framework"], default="family",
                    help="framework: the run on release_ext/by_framework.py's tables; labels say frameworks")
    a = ap.parse_args()
    global JOIN
    JOIN = a.join
    a.out.mkdir(parents=True, exist_ok=True)
    if not a.trace.exists():
        sys.exit(f"{a.trace} not found: run figures/fig2/fig2.py first")
    sys.path.insert(0, str(HERE.parent / "fig2"))
    import fig2 as f1  # imported here, not at the top, because fig2.py imports this file

    tr = pd.read_csv(a.trace, keep_default_na=False)
    tr["measured"] = tr.measured.astype(str).str.upper().eq("TRUE")
    import os
    SPELL = {"measured by TGA in the source paper": os.environ.get("FIG4_TGA", "thermogravimetry in the source paper"),
             GCMC_LONG: os.environ.get("FIG4_GCMC", "grand canonical Monte Carlo, flue gas")}
    tr["method"] = tr.method.map(lambda s: SPELL.get(s, s))   # spelled out
    if not a.with_lcd:
        tr = tr[tr.property.ne("LCD")]
    # the title names the refcode family (or, in the framework-id run, the framework); the formula goes in the caption
    fam = tr["label"].iloc[0] if "label" in tr and tr["label"].iloc[0] else f"refcode family {tr['family'].iloc[0]}"
    pairs, own = read_agreement(a.agreement)
    if a.layout == "new":
        make_figure_cm(tr, pairs, own, a.min_n, fam, a.out, a.name, f1, cells=a.cells, panel_b=a.panel_b,
                       within=read_within(a.agreement) if a.panel_b == "within" else None)
        print(f"written {a.out}/{a.name}.pdf/.tiff/.png  font {style.FONT}")
        return

    W = style.DOUBLE * 72                                   # figure laid out in points
    below = 44                                              # room under the grid for the rotated source names
    top_b = f1.trace_height(tr) + 12
    H = top_b + f1.T_H + len(SOURCES) * a.square * 72 + below
    fig = plt.figure(figsize=(W / 72, H / 72))
    f1.panel_trace(fig, tr, W, H, 0, "a", f"One framework across the databases: {fam}", key=True)
    ax_b = fig.add_axes([0, 0, 1, 1])
    panel_agreement(ax_b, pairs, own, a.min_n)
    x0 = (style.DOUBLE - len(SOURCES) * a.square) / 2 + 0.3  # grid centred together with its row labels
    place(ax_b, x0, below / 72, a.square, fig)
    fig.text(0, 1 - (top_b + 1) / H, "b", va="top", fontsize=9, weight="bold")
    fig.text(12 / W, 1 - (top_b + 1) / H, lab("Pore-limiting diameter for every pair of databases (exact CSD refcodes)"),
             va="top", fontsize=8, color=C_DARK)
    style.save(fig, a.out, a.name)
    print(f"written {a.out}/{a.name}.pdf/.tiff/.png  font {style.FONT}")


if __name__ == "__main__":
    main()
