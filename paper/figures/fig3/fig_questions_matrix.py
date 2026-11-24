"""Question map: which databases each question needs. Both lists, for the SI or as a working map.

The main-text figure is fig_questions.py, which imports panel (a) from here.

A drawing from a hand-made table, not a data plot: it needs no input files.
  (a) the 21 benchmark questions (G01-G21), with the three routes each is asked by;
  (b) 27 candidate questions without reference answers.
One row per question, one column per database. A filled circle means the question needs that database.
Purple rows need two or more databases, so no single database answers them; grey rows need one.

Where the table comes from
  (a) databases per question: twa-mof/benchmarks/csd_need_2026-11-09.md (read from each question's SQL);
      G21 from gold_kit/queries/G21.sql.
  (b) databases per question: twa-mof/for-titikarn/2026-11-11/candidate-benchmark-questions.md.
  The MarieCP column is EMPTY ON PURPOSE until the Marie trial has run. Fill MARIE below then.

Run (final files where Arial is installed):
    cd paper
    ~/.venvs/mof/bin/python figures/fig3/fig_questions_matrix.py
Writes fig_questions_matrix.pdf / .tiff / .png next to this script.
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle

HERE = Path(__file__).resolve().parent
for p in (HERE.parent, HERE.parent.parent / "figures"):
    if (p / "style.py").exists():
        sys.path.insert(0, str(p))
        break
import style  # noqa: E402

DARK, MID, LIGHT, BAND = "#2D2D2D", "#7A7A7A", "#D9D9D9", "#F3F3F3"
MULTI, SINGLE = "#440154", "#8C8C8C"      # viridis purple: two or more databases; grey: one
OK = "#21908C"                            # viridis teal: route gives the reference answer
FS = 7

# ------------------------------------------------------------------ databases (columns), in three groups
DBS = ["CSD", "CoRE MOF 2019", "CoRE MOF 2025", "Bio-MOF", "QMOF", "ARC-MOF",      # experimental, by refcode
       "MOFSimplify", "WS24", "SynMOF", "Park et al.", "NIST ISODB",                      # measured
       "Boyd–Woo", "ToBaCCo"]                                                       # hypothetical only
GROUPS = [("Experimental\nMOFs", 0, 6), ("\nMeasured", 6, 11), ("Hypothetical\n", 11, 13)]
C, C19, C25, BIO, Q, ARC, MS, WS, SYN, PARK, NIST, BW, TOB = range(13)
ALL = list(range(13))

# ------------------------------------------------------------------ (a) the 21 benchmark questions
A = [
    ("One named MOF", [
        ("G01", "PLD of UiO-66", [C, C25]),
        ("G03", "Space group, net of DUT-67", [C, C19]),
        ("G04", "Net of ZIF-8", [C, C19, C25, Q]),
        ("G14", "Synthesis conditions of ZIF-8", [SYN, PARK]),
        ("G19", "What is held on MOF-5", [C, C19, Q, NIST]),
        ("G20", "Pore diameters of HKUST-1", [C19, ARC, BW]),
    ]),
    ("Counts of MOFs", [
        ("G02", "Experimental MOFs with Cu", [C, C19, C25, Q]),
        ("G05", "Experimental MOFs, pcu net", [C19, C25, Q]),
        ("G06", "Surface area ≥ 2,500 m$^2$ g$^{-1}$", [C, C19, C25]),
        ("G07", "Zr node, carboxylate linker", [C, C19, C25, Q]),
        ("G13", "Distinct MOFs in the data", ALL),
    ]),
    ("Databases compared", [
        ("G08", "Water stability, measured only", [C25, WS]),
        ("G10", "PLD: CSD against CoRE MOF", [C, C25]),
        ("G16", "Highest uptake per database", [ARC, BW]),
        ("G17", "Measured, simulated uptake", [ARC, NIST]),
        ("G21", "Pore diameters out of order", [C, C19, C25, BIO, Q, ARC, MS, BW, TOB]),
    ]),
    ("One database", [
        ("G09", "Decomposition above 400 °C", [MS]),
        ("G11", "Highest uptake in Boyd–Woo", [BW]),
        ("G12", "Isotherms of DUT-67 (none)", [NIST]),
        ("G15", "Syntheses in water, 20–100 °C", [PARK]),
        ("G18", "Pore metrics against uptake", [BW]),
    ]),
]
SPARQL_NO = {"G17"}   # answered by a script over the NIST table, not on the graph
MARIE = {}            # e.g. {"G01": "yes", "G02": "part", "G03": "no"} once the trial has run

# ------------------------------------------------------------------ (b) the 27 candidate questions
B = [
    ("One named MOF", [
        ("3", "Thermal stability of UiO-66", [C25, MS]),
        ("7", "What is held on UiO-66", ALL),
        ("10", "Net of ZIF-8 by each method", [C19, Q]),
        ("17", "Is HKUST-1 water-stable?", [C25, WS]),
        ("20", "One structure, two databases?", [ARC, BW]),
    ]),
    ("Counts of MOFs", [
        ("5", "Both stabilities measured", [MS, WS]),
        ("13", "Cu MOFs without the CSD", ALL[1:]),
        ("21", "Hypothetical MOFs since made", ALL),
        ("22", "One MOFid, two databases", [ARC, BW, TOB]),
        ("23", "Hypothetical MOFs, refcode", [ARC, BW, TOB]),
        ("27", "Net: MOFid, CrystalNets", [C19, Q]),
    ]),
    ("Databases compared", [
        ("4", "Water stability predictions", [C25, WS]),
        ("6", "Biocompatible, water-stable", [BIO, WS]),
        ("11", "Net: CoRE MOF 2019, 2025", [C19, C25]),
        ("19", "Water-stable Zr MOFs for CO$_2$", [C25, ARC, WS]),
        ("24", "Park et al. against SynMOF", [SYN, PARK]),
    ]),
    ("One database", [
        ("1", "Uptake of one Boyd–Woo entry", [BW]),
        ("2", "Isotherms of Mg-MOF-74", [NIST]),
        ("8", "Source paper of a synthesis", [SYN]),
        ("9", "Synthesis of MOF-5", [PARK]),
        ("12", "Structures in ARC-MOF", [ARC]),
        ("15", "Measured band gap (none)", [Q]),
        ("18", "Groups that raise CO$_2$ uptake", [BW]),
        ("25", "Units of HKUST-1 isotherms", [NIST]),
        ("26", "Net of one Boyd–Woo entry", [BW]),
    ]),
    ("No database holds the answer", [
        ("14", "CSD question without the CSD", []),
        ("16", "Hypothetical MOF water-stable?", []),
    ]),
]

# ------------------------------------------------------------------ geometry (cm), drawn at final size
W = style.DOUBLE_CM
RH, CW = 0.37, 0.27                 # row height, column width
IDW = 0.62
LABW_A, LABW_B = 3.4, 3.6               # id and label widths
HEAD = 2.45                          # room for rotated database names
RW = 0.3                             # route column width (panel a)
XA = 0.05
RGAP = 0.5                           # gap between the matrix and the route columns
XB = XA + IDW + LABW_A + 13 * CW + RGAP + 3 * RW + 0.3
nrows = lambda P: sum(len(q) + 1 for _, q in P)
H = HEAD + 0.75 + max(nrows(A), nrows(B)) * RH + 0.9

def panel(ax, H, x0, P, letter, title, routes):
    xm = x0 + IDW + (LABW_A if routes else LABW_B)                      # left edge of the matrix
    top = H - 0.3
    ax.text(x0, top, letter, fontsize=8.5, weight="bold", color=DARK, va="top")
    ax.text(x0 + 0.4, top - 0.02, title, fontsize=FS + 0.5, weight="bold", color=DARK, va="top")
    y0 = top - 0.75 - HEAD                     # top of the first row
    ytot = y0 - nrows(P) * RH
    # column group bands and names
    for k, (g, a, b) in enumerate(GROUPS):
        if k % 2 == 0:
            ax.add_patch(Rectangle((xm + a * CW, ytot), (b - a) * CW, y0 - ytot + HEAD - 0.42, fc=BAND, ec="none", zorder=0))
        ax.text(xm + (a + b) / 2 * CW, y0 + HEAD - 0.36, g, fontsize=FS,
                color=DARK, ha="center", va="bottom", linespacing=0.95)
    for j, d in enumerate(DBS):
        ax.text(xm + (j + 0.5) * CW + 0.02, y0 + 0.08, d, fontsize=FS, color=DARK, rotation=90, ha="center", va="bottom")
    if routes:
        xr = xm + 13 * CW + RGAP
        for j, r in enumerate(["SQL", "SPARQL", "MarieCP"]):
            ax.text(xr + (j + 0.5) * RW + 0.02, y0 + 0.08, r, fontsize=FS, color=DARK, rotation=90, ha="center", va="bottom")
        ax.text(xr + 1.5 * RW, y0 + HEAD - 0.36, "Asked\nin", fontsize=FS, color=DARK, ha="center", va="bottom", linespacing=0.95)
    y = y0
    n_multi = n = 0
    for gname, qs in P:
        y -= RH
        ax.text(x0, y + RH * 0.36, gname, fontsize=FS, weight="bold", color=DARK, va="center")
        ax.plot([x0, xm + 13 * CW + (RGAP + 3 * RW if routes else 0)], [y + 0.04, y + 0.04], color=MID, lw=0.5)
        for qid, text, dbs in qs:
            y -= RH
            yc = y + RH / 2
            n += 1
            multi = len(dbs) > 1
            n_multi += multi
            col = MULTI if multi else SINGLE
            ax.text(x0 + IDW - 0.1, yc, qid, fontsize=FS, color=col, ha="right", va="center", weight="bold" if multi else "normal")
            ax.text(x0 + IDW, yc, text, fontsize=FS, color=DARK, va="center")
            for j in range(13):
                cx = xm + (j + 0.5) * CW
                if j in dbs:
                    ax.add_patch(Circle((cx, yc), 0.095, fc=col, ec="none", zorder=3))
                else:
                    ax.add_patch(Circle((cx, yc), 0.022, fc=LIGHT, ec="none", zorder=2))
            if multi:                                           # line joining the databases a question needs
                ax.plot([xm + (min(dbs) + 0.5) * CW, xm + (max(dbs) + 0.5) * CW], [yc, yc], color=col, lw=0.7, zorder=2)
            if routes:
                marks = ["yes", "no" if qid in SPARQL_NO else "yes", MARIE.get(qid)]
                for j, m in enumerate(marks):
                    cx, s = xr + (j + 0.5) * RW, 0.085
                    if m == "yes":
                        ax.add_patch(Rectangle((cx - s, yc - s), 2 * s, 2 * s, fc=OK, ec=OK, lw=0.6, zorder=3))
                    elif m == "part":
                        ax.add_patch(Rectangle((cx - s, yc - s), 2 * s, 2 * s, fc="white", ec=OK, lw=0.6, zorder=3))
                        ax.add_patch(Rectangle((cx - s, yc - s), s, 2 * s, fc=OK, ec="none", zorder=3))
                    elif m == "no":
                        ax.add_patch(Rectangle((cx - s, yc - s), 2 * s, 2 * s, fc="white", ec=OK, lw=0.6, zorder=3))
                    else:                                       # not run yet
                        ax.plot([cx - 0.05, cx + 0.05], [yc, yc], color=LIGHT, lw=0.8, zorder=3)
    return n, n_multi, ytot


def new_axes(w, h):
    fig = plt.figure(figsize=(w / 2.54, h / 2.54))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.set_aspect("equal")
    ax.axis("off")
    return fig, ax


def legend(ax, x, yl, routes=True):
    ax.add_patch(Circle((x, yl), 0.095, fc=MULTI, ec="none"))
    ax.text(x + 0.2, yl, "needs two or more databases", fontsize=FS, color=DARK, va="center")
    ax.add_patch(Circle((x + 4.3, yl), 0.095, fc=SINGLE, ec="none"))
    ax.text(x + 4.5, yl, "needs one", fontsize=FS, color=DARK, va="center")
    if not routes:
        return
    yl -= 0.42
    s = 0.085
    ax.add_patch(Rectangle((x - s, yl - s), 2 * s, 2 * s, fc=OK, ec=OK, lw=0.6))
    ax.text(x + 0.2, yl, "gives the reference answer", fontsize=FS, color=DARK, va="center")
    ax.add_patch(Rectangle((x + 4.3 - s, yl - s), 2 * s, 2 * s, fc="white", ec=OK, lw=0.6))
    ax.text(x + 4.5, yl, "does not", fontsize=FS, color=DARK, va="center")
    ax.plot([x + 6.0 - 0.05, x + 6.0 + 0.05], [yl, yl], color=MID, lw=0.8)
    ax.text(x + 6.2, yl, "not yet run", fontsize=FS, color=DARK, va="center")


if __name__ == "__main__":
    fig, ax = new_axes(W, H)
    na, ma, ya = panel(ax, H, XA, A, "a", "Benchmark questions, with reference answers", True)
    nb, mb, yb = panel(ax, H, XB, B, "b", "Candidate questions, not yet answered", False)
    print(f"(a) {ma} of {na} need two or more databases; (b) {mb} of {nb}")
    legend(ax, XA + 0.1, ya - 0.45)
    style.save(fig, HERE, "fig_questions_matrix")
