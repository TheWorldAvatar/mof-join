"""Figure 1: how the joined sources relate to each other.

A drawing, not a data plot: every relation comes from the table of sources in the supplementary information,
checked against each source's paper. It needs no input files.

How to read it
  - One box per source. Blue boxes hold computed values, orange boxes values measured in papers
    (same colours as the source panel of the figure that follows).
  - Solid arrow: takes its structures from. Dashed arrow: uses a model trained on that source's values.
  - The tag in the top-right corner of a box is the identifier the source is joined by:
    refcode = CSD refcode (counted by refcode family), entry = the source's own entry (hypothetical
    structures, never merged across sources), name + DOI = framework name and paper.
  - Takeaway: the computed sources share their structures, so agreement between them is partly built in;
    the measured sources at the bottom are the only independent evidence.

Run (any machine with matplotlib; make the final files where Arial is installed):
    cd paper
    ~/.venvs/mof/bin/python figures/fig1/fig1.py
Writes fig1.pdf / .tiff / .png next to this script.
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle

HERE = Path(__file__).resolve().parent
import argparse
_ap = argparse.ArgumentParser(description="Figure 1")
_ap.add_argument("--out", type=Path, default=HERE, help="output folder (default: next to this script)")
OUT = _ap.parse_args().out
for p in (HERE.parent,):  # figures/style.py
    if (p / "style.py").exists():
        sys.path.insert(0, str(p))
        break
import style  # noqa: E402

DARK, MID = "#2D2D2D", "#7A7A7A"
FILL_COMP, FILL_MEAS, FILL_ORIGIN, BAND = "#C4E5F7", "#F6DCA6", "#FFFFFF", "#F5F5F5"  # as in the source panel
EDGE = "#4D4D4D"
LW = 0.7
FS_NAME, FS_TEXT = 7.5, 7  # RSC: nothing under 7 pt

W, H = style.DOUBLE_CM, 10.15  # cm; drawn at final size, 1 data unit = 1 cm
fig = plt.figure(figsize=(W / 2.54, H / 2.54))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.set_aspect("equal")
ax.axis("off")

LINE = 0.31  # line spacing in cm at 7 pt


def box(x, y, w, h, name, lines=(), tag=None, fill=FILL_COMP):
    """Rounded box with the name in bold, up to two short lines, and the join identifier top right."""
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.12",
                                fc=fill, ec=EDGE, lw=LW, zorder=2))
    top = y + h - 0.13
    ax.text(x + 0.14, top, name, fontsize=FS_NAME, weight="bold", color=DARK, va="top", ha="left", zorder=3)
    if tag:
        ax.text(x + w - 0.12, top, tag, fontsize=FS_TEXT, style="italic", color=DARK, va="top", ha="right", zorder=3)
    for i, s in enumerate(lines):
        ax.text(x + 0.14, top - 0.36 - i * LINE, s, fontsize=FS_TEXT, color=DARK, va="top", ha="left", zorder=3)


DASH = (0, (3.5, 2.5))


def path(points, dashed=False):
    """Polyline through points with an arrow head on the last segment."""
    ls = DASH if dashed else "-"
    if len(points) > 2:
        xs, ys = zip(*points[:-1])
        ax.plot(xs, ys, color=EDGE, lw=LW, ls=ls, solid_capstyle="butt", zorder=1)
    ax.add_patch(FancyArrowPatch(points[-2], points[-1], arrowstyle="-|>,head_length=2.6,head_width=1.5",
                                 color=EDGE, lw=LW, ls=ls, shrinkA=0, shrinkB=0, zorder=1))


# ---------------------------------------------------------------- column headers
YH = H - 0.25
ax.text(0.3, YH, "Origin", fontsize=FS_TEXT, weight="bold", color=DARK, va="top")
ax.text(3.55, YH, "Structures copied from the CSD", fontsize=FS_TEXT, weight="bold", color=DARK, va="top")
ax.text(9.65, YH, "Built on other databases, or generated", fontsize=FS_TEXT, weight="bold", color=DARK, va="top")

# ---------------------------------------------------------------- geometry (cm)
BH, GAP = 1.25, 0.42                      # box height, vertical gap
MW, MG, MY, MH = 3.06, 0.29, 0.62, 1.4   # measured boxes: width, gap, bottom, height
BAND_TOP = MY + MH + 0.45                 # grey band behind the measured sources
ROW3 = BAND_TOP + 0.78                    # bottom row of computed sources; dashed arrows run in between
ROWS = [ROW3 + (3 - i) * (BH + GAP) for i in range(4)]     # bottoms of the four rows, top first
XB, WB = 3.55, 5.35                       # column of sources copied from the CSD
XC, WC = 9.65, 7.15                       # column of sources built on others
XA, WA = 0.3, 2.55                        # origin

# origin
yc_mid = (ROWS[3] + ROWS[0] + BH) / 2
box(XA, yc_mid - 0.8, WA, 1.6, "CSD", ["deposited crystal", "structures"], fill=FILL_ORIGIN)

# copied from the CSD
box(XB, ROWS[0], WB, BH, "CSD MOF Subset", ["as deposited, guests left in", "pore sizes"], "refcode")
box(XB, ROWS[1], WB, BH, "Bio-MOF", ["CSD structures", "biocompatibility label"], "refcode")
box(XB, ROWS[2], WB, BH, "CoRE MOF 2019", ["solvent removed", "pore sizes"], "refcode")
box(XB, ROWS[3], WB, BH, "CoRE MOF 2025", ["solvent removed", "pore sizes, predicted stability"], "refcode")

# built on other sources, or generated
WG = (WC - 0.5) / 2
box(XC, ROWS[0], WG, BH, "Boyd–Woo", ["generated", "simulated CO$_2$ uptake"], "entry")
box(XC + WG + 0.5, ROWS[0], WG, BH, "ToBaCCo", ["generated", "simulated uptake"], "entry")
box(XC, ROWS[1], WC, BH, "ARC-MOF, hypothetical", ["structures from these and other generated databases",
                                                     "simulated CO$_2$ and N$_2$ uptake"], "entry")
box(XC, ROWS[2], WC, BH, "ARC-MOF, experimental", ["CoRE MOF 2019 and CSD MOF Collection structures",
                                                     "simulated CO$_2$ and N$_2$ uptake"], "refcode")
box(XC, ROWS[3], WC, BH, "QMOF", ["CoRE MOF 2019 structures relaxed with DFT",
                                  "DFT properties; also generated structures"], "refcode, entry")

# measured in papers (independent)
ax.add_patch(Rectangle((0.15, 0.5), W - 0.3, BAND_TOP - 0.5, fc=BAND, ec="none", zorder=0))
ax.text(W - 0.3, BAND_TOP - 0.1, "Measured in papers, independent of the computed values above",
        fontsize=FS_TEXT, weight="bold", color=DARK, va="top", ha="right")
MX = [0.3 + i * (MW + MG) for i in range(5)]
box(MX[0], MY, MW, MH, "MOFSimplify", ["decomposition", "temperatures"], "refcode", FILL_MEAS)
box(MX[1], MY, MW, MH, "WS24", ["water stability", "classes"], "refcode", FILL_MEAS)
box(MX[2], MY, MW, MH, "SynMOF", ["synthesis", "conditions"], "refcode", FILL_MEAS)
box(MX[3], MY, MW, MH, "Park et al.", ["synthesis procedures", "mined from papers"], "name + DOI", FILL_MEAS)
box(MX[4], MY, MW, MH, "NIST", ["adsorption", "isotherms"], "name + DOI", FILL_MEAS)

# ---------------------------------------------------------------- solid arrows: takes its structures from
xt = XA + WA + 0.3                                  # trunk from the CSD
ax.plot([XA + WA, xt], [yc_mid, yc_mid], color=EDGE, lw=LW, zorder=1)
ax.plot([xt, xt], [ROWS[3] + BH / 2, ROWS[0] + BH / 2], color=EDGE, lw=LW, zorder=1)
for r in ROWS:
    path([(xt, r + BH / 2), (XB, r + BH / 2)])

xj = XB + WB + 0.32                                 # CoRE MOF 2019 to ARC-MOF experimental and QMOF
yc19 = ROWS[2] + BH / 2
path([(XB + WB, yc19), (XC, yc19)])
ax.plot([xj, xj], [yc19, ROWS[3] + BH / 2], color=EDGE, lw=LW, zorder=1)
path([(xj, ROWS[3] + BH / 2), (XC, ROWS[3] + BH / 2)])

for xg in (XC + WG / 2, XC + WG + 0.5 + WG / 2):    # Boyd-Woo and ToBaCCo into ARC-MOF hypothetical
    path([(xg, ROWS[0]), (xg, ROWS[1] + BH)])

# ---------------------------------------------------------------- dashed arrows: uses a model trained on
YR = BAND_TOP + 0.36                                # routing line between CoRE MOF 2025 and the band
core25_bottom = ROWS[3]


def dashed(points, label, lx, ly, ha="left"):
    path(points, dashed=True)
    ax.text(lx, ly, label, fontsize=FS_TEXT, color=DARK, ha=ha, va="center",
            bbox=dict(fc="white", ec="none", pad=0.6), zorder=3)


x_ms = MX[0] + MW / 2
dashed([(x_ms, MY + MH), (x_ms, YR), (XB + 0.9, YR), (XB + 0.9, core25_bottom)], "thermal models", x_ms + 0.12, YR + 0.0)
x_ws = MX[1] + MW / 2
dashed([(x_ws, MY + MH), (x_ws, core25_bottom)], "water model", x_ws + 0.12, YR)
x_q = XC + 1.6
dashed([(x_q, core25_bottom), (x_q, YR), (XB + WB - 0.9, YR), (XB + WB - 0.9, core25_bottom)], "charge model",
       (x_q + XB + WB - 0.9) / 2, YR)

# ---------------------------------------------------------------- key (bottom line)
ky = 0.22
path([(0.3, ky), (1.3, ky)])
ax.text(1.45, ky, "takes its structures from", fontsize=FS_TEXT, color=DARK, va="center")
path([(5.0, ky), (6.0, ky)], dashed=True)
ax.text(6.15, ky, "uses a model trained on", fontsize=FS_TEXT, color=DARK, va="center")
ax.text(9.65, ky, "tag: identifier the database is joined by", fontsize=FS_TEXT, style="italic", color=DARK, va="center")

OUT.mkdir(parents=True, exist_ok=True)
style.save(fig, OUT, "fig1")
print("wrote", OUT / "fig1.pdf")
