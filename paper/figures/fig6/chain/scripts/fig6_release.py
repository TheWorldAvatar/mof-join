"""Use-case figure: hypotheticals that were made, and which changes to them the joined data support.

Run from the top folder after realised_hyp.py, recommend.py (with csd_not_made.py), functionalisation.py,
linkers.py and the UiO-66 picture (see README order in fig6.md):
    cd paper
    ~/.venvs/mof/bin/python paper_figures/fig6/fig6.py

(a) Two funnels. Anchors: hypothetical structures, those matched as a structure to a made framework (exact copy or
    version), those with resolved building blocks, those with measured stability and CO2 isotherms (C1). Candidates
    around the anchors: one linker type replaced on the same node and net (C2 chemistry), simulated CO2 comparable with
    the anchor's (same source and method), clearly higher (C3), same linker decorated or ring-fused, not found in the
    CSD (C4). The closeness test (C2 near) is reported for the best candidate in (b), not as a funnel step.
(b) The example framework (hofmann picture of the CSD structure; default MIL-47(V)) and two variants with every BDC
    replaced: a decorated linker (cyclobutyl-fused BDC) and a new backbone (diethyl-muconate), with linker pictures
    (xyzrender), simulated CO2 and the rank from the framework in descriptor space.
(c) Simulated CO2 uptake of decorated candidates over their anchor, per added group (grey points, median as a bar), with
    measured ratios from NIST isotherms at about 298 K and 0.15 bar for functionalised UiO-66, MIL-53(Al) and MOF-5 (red),
    matched by material name.
(d) No projection: every variant of the example framework, its distance (or rank) from the framework in the
    block-weighted descriptor space against its simulated uptake relative to the framework; the two variants of (b)
    circled; in grey the framework's 50 nearest structures of any other chemistry (nearest_k.csv: other records of the
    framework, mixed-linker variants, other frameworks). Distances come from recommend.py (dist_block, cutk_block);
    older candidates.csv files give ranks.
Writes fig6.{pdf,tiff,png} (double column, 17.1 cm) and fig6_numbers.md next to this script, and the ESI figure of the
added groups as si_fig3.{pdf,tiff,png} in paper_figures/si_fig3/ (--si-out, --si-name).
"""
import argparse, re
from pathlib import Path

import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sys; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import style  # Arial/Helvetica, text 7 pt or larger, RSC column widths (paper_figures/style.py)

HERE = Path(__file__).resolve().parent
STACK = HERE.parents[1]
C_DARK, C_MID = "#2D2D2D", "#7A7A7A"
FS = 7                                         # text size (pt); 8 in the three-panel layout (main sets it)
C_EXP, C_HYP = "#d1495b", "#9a9a9a"           # red experimental, grey hypothetical, as in Figs 1-3
C_DEC, C_BACK = "#21918c", "#440154"          # viridis: decorated same linker, different backbone
# worked examples for panels (b) and (d): the made framework (anchor refcode prefix, picture, metal) and two variants with every
# BDC replaced, one decorated (same linker with a ring fused on) and one new backbone
EXAMPLES = {
    # MIL-47(V) is realised twice (WIDQEG, JUMCOL); the DB1 variants hang off JUMCOL (its own ARC-MOF record), the NIST
    # isotherms are linked by name to WIDQEG. Both are the same framework, so evidence is read over both refcodes.
    "mil47": dict(name="MIL-47(V)", refcodes=("WIDQEG", "JUMCOL"), variant_refcode="JUMCOL", metal="V",
                  picture="WIDQEG_hofmann.png", cell=(6.818, 16.143, 13.939), cif="structures/cif/WIDQEG.cif",   # cell for the pore scale
                  variants=[("DB1-MIL47V-irmof6_B_No1", "linker_irmof6.png", "+ cyclobutyl-fused BDC"),
                            ("DB0-m9_o12_o12_f0_sra.sym.6", "linker_et2muc.png", "+ diethyl-muconate")],
                  anchor_entry="DB1-MIL47V-BDC_B_No1"),
    "uio66": dict(name="UiO-66", refcodes=("RUBTAK03", "RUBTAK01"), variant_refcode="RUBTAK03", metal="Zr",
                  picture="RUBTAK03_hofmann.png", cell=None, cif=None,   # cubic cage structure: no channel view, no pore discs
                  variants=[("DB1-Uio66Zr-irmof6_A_No4", "linker_irmof6.png", "+ cyclobutyl-fused BDC"),
                            ("DB1-Uio66Zr-irmof8_A_No19", "linker_ndc26.png", "+ 2,6-NDC")],
                  anchor_entry="DB1-Uio66Zr-BDC_A-NiC4_No1"),
}

# ARC-MOF DB1 linker tokens (IRMOF-n codes) and known linker SMILES -> short names for labels; everything else is
# labelled by its kind from functionalisation.py (decorated: the added group; new backbone: "new linker")
TOKEN_NAME = {"BDC": "BDC", "irmof2": "bromo-BDC", "irmof3": "amino-BDC", "irmof6": "cyclobutyl-fused BDC",
              "irmof7": "1,4-NDC", "irmof8": "2,6-NDC", "irmof10": "BPDC", "irmof12": "pyrene-DC (HPDC)",
              "irmof14": "pyrene-2,7-DC", "irmof16": "TPDC", "irmof20": "thieno[3,2-b]thiophene-DC",
              "ADC": "acetylenedicarboxylate"}
# Other-chemistry picks have no MOFid in ARC-MOF (hMOF, DB5); their chemistry was read from the CIF
# (structures/cif/<entry>.cif, arc_cif.py). Checked: hMOF 1002240 = V-O chains (the MIL-47 node) with BDC and
# 3-propyl-2,6-naphthalenedicarboxylate 1:1, so it is a mixed-linker MIL-47(V) variant that the chemistry route missed.
OTHER_LABEL = {"DB5-hypotheticalMOF_1002240_0_0_3_13_9_12": "V chains, BDC + propyl-NDC"}
OTHER_LINKERS = {"DB5-hypotheticalMOF_1002240_0_0_3_13_9_12": ["BDC", "prNDC"]}   # linker pictures (linkers.py tokens) shown in (b)
                                                                                    # instead of the framework
OTHER_NOTE = {"DB5-hypotheticalMOF_1002240_0_0_3_13_9_12": "V-O chains (the MIL-47 node) with BDC and 3-propyl-2,6-naphthalenedicarboxylate "
              "1:1 (its CIF and MOFid run): a mixed-linker variant of the framework, part of the BDC replaced"}
SMILES_NAME = {"[O-]C(=O)c1ccc(cc1)C(=O)[O-]": "BDC", "[O-]C(=O)c1cc(C)c(cc1C)C(=O)[O-]": "2,5-dimethyl-BDC",
               "CCC(=CC(=O)[O-])C(=CC(=O)[O-])CC": "diethyl-muconate", "[O-]C(=O)C=CC=CC(=O)[O-]": "muconate",
               "[O-]C(=O)c1ccc(c2c1CC2)C(=O)[O-]": "cyclobutyl-fused BDC", "[O-]C(=O)C#CC(=O)[O-]": "acetylenedicarboxylate",
               # RDKit canonical forms, as recommend.py writes them
               "O=C([O-])c1ccc(C(=O)[O-])cc1": "BDC", "O=C([O-])c1ccc(C(=O)[O-])c2c1CC2": "cyclobutyl-fused BDC",
               "Cc1cc(C(=O)[O-])ccc1C(=O)[O-]": "methyl-BDC", "CCCc1cc2cc(C(=O)[O-])ccc2cc1C(=O)[O-]": "propyl-NDC",
               "O=C([O-])C#CC(=O)[O-]": "acetylenedicarboxylate", "O=C([O-])C=CC=CC(=O)[O-]": "muconate",
               "[O-]C(=O)c1ccc2c(c1)ccc(c2)C(=O)[O-]": "2,6-NDC", "O=C([O-])c1ccc2cc(C(=O)[O-])ccc2c1": "2,6-NDC",
               "[O-]C(=O)C=CC=C(C(=O)[O-])C": "methyl-muconate", "[O-]C(=O)c1ccc(cc1)c1ccc(cc1)C(=O)[O-]": "BPDC"}


def smiles_name(smi):
    """Short linker name for a SMILES in any writing (exact key, else RDKit canonical of both sides); None if unknown."""
    if smi in SMILES_NAME:
        return SMILES_NAME[smi]
    try:
        from rdkit import Chem
        can = lambda x: Chem.MolToSmiles(Chem.MolFromSmiles(x, sanitize=False)) if Chem.MolFromSmiles(x, sanitize=False) else x
        c = can(smi)
        return next((v for k, v in SMILES_NAME.items() if can(k) == c), None)
    except ImportError:
        return None

# NIST material names (about 298 K) for the measured side of (c): parent, then group -> names of the functionalised version
MEASURED = {
    "UiO-66": (["UiO-66"], {"amino": ["UiO-66-NH2", "UiO-66(Zr)-NH2"], "nitro": ["UiO-66-NO2"], "bromo": ["UiO-66-Br"],
                            "methyl": ["UiO-66-CH3"], "hydroxy": ["UiO-66-(OH)2", "opt-UiO-66(Zr)-(OH)2"],
                            "fluoro": ["UiO-66-(F)4"], "carboxylic acid": ["UiO-66-(COOH)2", "UiO-66-(COOH)4"]}),
    "MIL-53(Al)": (["MIL-53(Al)"], {"amino": ["NH2-MIL-53(Al)", "Amino-MIL-53(Al)", "Al-MIL-53-100%NH2"]}),
    "MOF-5": (["IRMOF-1"], {"amino": ["IRMOF-3"]}),
}
MARK = {"UiO-66": "D", "MIL-53(Al)": "s", "MOF-5": "^"}
# (c) simulated points take the marker of the measured series of the same framework: MOF-5 variants
# (PEDRIA) triangles, UiO-66 variants (RUBTAK01/03) diamonds; MIL-47(V) variants (WIDQEG/JUMCOL) squares like the measured
# MIL-53(Al) series, the same framework type with Al instead of V. Variants of other frameworks stay circles.
# matplotlib draws D and s larger and ^ smaller than o at the same area: factors that make the shapes look one size
N_BELOW = None                                # panel c: structures below the fixed y floor (set by panel_near)
N_CLOSED = None                               # of these, with a largest free sphere below 3.3 A
Y_FLOOR = 0.1                                 # panel c y floor (mmol/g)
AREA = {"o": 1.0, "^": 1.35, "s": 0.8, "D": 0.6}
SIM_MARK = {"PEDRIA": ("^", "MOF-5"), "RUBTAK01": ("D", "UiO-66"), "RUBTAK03": ("D", "UiO-66"), "WIDQEG": ("s", "MIL-47(V)"),
            "JUMCOL": ("s", "MIL-47(V)")}
ROWS = ["sulfonic acid", "ethyl", "fused benzo", "methyl", "methoxy", "fused cyclobutyl (IRMOF-6)", "hydroxy",
        "carboxylic acid", "amino", "formyl", "nitro", "cyano", "chloro", "fluoro", "bromo", "iodo"]
SHORT = {"fused cyclobutyl (IRMOF-6)": "fused cyclobutyl", "carboxylic acid": "carboxylic acid"}


def label(fig, ax, t, dx=0.045, top=None):
    p = ax.get_position()
    fig.text(p.x0 - dx, top if top is not None else p.y1 + 0.01, t, fontsize=9, weight="bold", va="top")


def funnel_colours(n, cmap="plasmidis", crange=(0.05, 0.72)):
    """One colour per step of a funnel from a cmweather map (dark purple at the top to green at the bottom), the
    range cut so white counts stay readable; viridis if cmweather is not installed."""
    try:
        import cmweather  # noqa: F401  registers its maps with matplotlib
        cm = plt.get_cmap(cmap)
    except (ImportError, ValueError):
        print("cmweather not installed: funnel uses viridis (pip install cmweather)"); cm = plt.get_cmap("viridis")
    return [cm(v) for v in np.linspace(crange[0], crange[1], max(n, 2))[:n]]


def panel_funnel(ax, steps, half=0.13, floor=0.04):
    """Centred bars; half-width = floor + log10(count) / log10(largest count) * (half - floor), so a count of 1 gives the
    floor (room for the white number) and the largest count the full half-width. Groups separated by a heading line;
    each group runs through the same colour sequence (funnel_colours), so colour marks the depth of the step only."""
    ax.set_xlim(0, 1); ax.set_ylim(len(steps) - 0.5, -0.6); ax.axis("off")
    top = max(np.log10(n) for _, n, _, _ in steps if n is not None)
    groups, cur = [], []
    for st in steps:
        if st[1] is None:
            cur = []; groups.append(cur)
        else:
            cur.append(st)
    cols = {}
    for grp in groups:
        for st, col in zip(grp, funnel_colours(len(grp))):
            cols[id(st)] = col
    y, cx, prev = 0, floor + half, None            # the count (white) inside its bar
    for st in steps:
        head, n, text, _ = st
        if n is None:                                   # a heading
            ax.text(0.0, y + 0.15, head, fontsize=FS + 0.5, weight="bold", color=C_DARK, va="center")
            y += 1.0; prev = None; continue
        col = cols[id(st)]
        w = floor + np.log10(max(n, 1)) / top * (half - floor)
        if prev is not None:                            # the funnel wall between two steps, in the lower bar's colour
            pw, py = prev
            ax.fill([cx - pw, cx + pw, cx + w, cx - w], [py + 0.36, py + 0.36, y - 0.36, y - 0.36], color=col, alpha=0.25, lw=0)
        ax.barh(y, 2 * w, left=cx - w, height=0.72, color=col, lw=0)
        ax.text(cx, y, f"{n:,}", fontsize=FS, va="center", ha="center", color="white", weight="bold")
        ax.text(2 * (floor + half) + 0.02, y, text, fontsize=FS, va="center", color=C_DARK)
        prev = (w, y); y += 1.0


# shorter step labels for (a) in the three-panel layout; the caption carries the rest
STEP_SHORT = {"Variants of the made frameworks": "Variants", "linker replaced, fully or in part": "linker replaced",
              "clearly higher uptake (≥1.5×)": "clearly higher uptake", "pores open to CO$_2$": "pores open"}


def panel_cascade(ax, steps, right=None, short=None, bar_h=0.68):
    """(a) ("I like the cascade option"): one bar per filter on a log axis, the count inside
    the bar (or at its end when the bar is short), the label to the right of the axis. With `right` (axes widths) the
    number each filter removed is written in grey there; off by default (no grey numbers, less text).
    Colours as in panel_funnel (one sequence per group)."""
    from matplotlib.transforms import blended_transform_factory as blend
    tr = blend(ax.transAxes, ax.transData)
    rows = list(steps)
    top = max(n for _, n, _, _ in rows if n is not None)
    xmax = 10 ** np.ceil(np.log10(top))
    ax.set_xscale("log"); ax.set_xlim(0.7, xmax); ax.set_ylim(len(rows) - 0.5, -0.6)
    ticks = [t for t in (1, 100, 1e4, 1e6, 1e8) if t <= xmax]
    ax.set_xticks(ticks); ax.set_xticklabels(["1", "100", "10$^4$", "10$^6$", "10$^8$"][:len(ticks)])
    ax.tick_params(axis="x", width=0.5, length=2, labelsize=FS, pad=1); ax.set_yticks([])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_linewidth(0.5)
    groups, cur = [], []
    for st in rows:
        if st[1] is None:
            cur = []; groups.append(cur)
        else:
            cur.append(st)
    cols = {}
    for grp in groups:
        for st, col in zip(grp, funnel_colours(len(grp))):
            cols[id(st)] = col
    y, prev = 0, None
    for st in rows:
        head, n, text, _ = st
        if short:
            head, text = short.get(head, head), short.get(text, text)
        if n is None:                                   # a heading
            ax.text(0.0, y + 0.1, head, fontsize=FS + 0.5, weight="bold", color=C_DARK, va="center", ha="left", transform=tr, clip_on=False)
            y += 1.0; prev = None; continue
        ax.barh(y, max(n, 0), left=0.7, height=bar_h, color=cols[id(st)], lw=0)
        if n >= 300:
            ax.text(n / 1.25, y, f"{n:,}", fontsize=FS, va="center", ha="right", color="white", weight="bold")
        else:
            ax.text(max(n, 1) * 1.3, y, f"{n:,}", fontsize=FS, va="center", ha="left", color=C_DARK, weight="bold")
        ax.text(1.06, y, text, fontsize=FS, va="center", ha="left", color=C_DARK, transform=tr, clip_on=False)
        if right and prev is not None and prev > n:     # what this filter removed (optional)
            ax.text(right, y, f"−{prev - n:,}", fontsize=FS, va="center", ha="right", color=C_MID, transform=tr, clip_on=False)
        prev = n; y += 1.0


C_PORE = "#46327e"                              # pore discs behind the framework picture, as in the graphical abstract (toc.py)


def pore_lcd(refcode, R, core_csv=None):
    """Largest cavity diameter (A) of a refcode from the CoRE MOF 2019 table (--core-csv, else the earlier copy;
    median over its rows); None if absent."""
    import csv
    for p in [core_csv, R / "inputs_2026-10-27/core2019final2.csv"]:
        if p and p.exists():
            rows = [r for r in csv.DictReader(open(p, newline="", encoding="utf-8-sig"))
                    if (r.get("csd_refcode") or "").strip().upper() == refcode or (r.get("filename_x") or "").upper().startswith(refcode)]
            v = [float(r["LCD"]) for r in rows if (r.get("LCD") or "").strip()]
            print(f"pores: {refcode} CoRE MOF 2019 rows {len(rows)}, LCD {np.median(v) if v else None} A ({p})")
            return float(np.median(v)) if v else None
    print("pores: core2019final2.csv not in results/inputs_2026-10-27 (pass --lcd or --no-pores)"); return None


def pore_channels(img, cell):
    """Centres (fractions of the width, of the height from the top) of the white regions closed on all sides in a
    channel-view picture, and the scale in fractions of the width per A read from the channel repeats: horizontal
    repeat = one cell length, vertical repeat (2 x row step of the rhombic net) = the other (as in toc.py)."""
    from scipy import ndimage
    wh = (img[..., :3] > 0.97).all(-1); lab, n = ndimage.label(wh); Hp, Wp = wh.shape
    edge = set(np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    size = ndimage.sum(wh, lab, range(1, n + 1)); inner = [i for i in range(1, n + 1) if i not in edge]
    if not inner:
        return [], None
    big = max(size[i - 1] for i in inner); keep = [i for i in inner if size[i - 1] > 0.25 * big]
    c = np.array([ndimage.center_of_mass(wh, lab, i)[::-1] for i in keep])          # (x, y) in pixels
    if len(c) < 2:
        print("pores: only one closed channel, no scale"); return [], None
    d = c[:, None, :] - c[None]; dx, dy = np.abs(d[..., 0]), np.abs(d[..., 1]); tol = 0.05 * min(Hp, Wp)
    hx = dx[(dy < tol) & (dx > tol)]; vy = dy[dy > tol]
    L = list(cell); kk = int(np.argmin(L)); p, q = [L[i] for i in range(3) if i != kk]   # the two long axes span the view
    if hx.size and vy.size:
        h_rep, v_rep = hx.min(), 2 * vy.min()
        lh, lv = (p, q) if abs(v_rep / h_rep - q / p) < abs(v_rep / h_rep - p / q) else (q, p)
        scales = [h_rep / lh, v_rep / lv]
        print(f"pores: channel repeats {h_rep:.0f} x {v_rep:.0f} px = {lh} x {lv} A, {scales[0]:.2f} and {scales[1]:.2f} px per A"
              + ("  WARNING: the two repeats disagree by more than 3%" if abs(scales[0] / scales[1] - 1) > 0.03 else ""))
    elif hx.size:
        scales = [hx.min() / max(p, q)]
    else:
        scales = [2 * vy.min() / max(p, q)]
    print(f"pores: {len(c)} closed channels in the picture")
    return [(x / Wp, y / Hp) for x, y in c], float(np.mean(scales)) / Wp



C_POLY_V, C_O = "#21918c", "#e8312a"            # V polyhedra as in the framework picture (hofmann, teal); O red as in the linker pictures


def draw_corner(ax, data, tilt=12, spin=20, label="μ$_2$-O"):
    """Two VO6 octahedra sharing one corner (the mu2-O), from node_corner.py: x along V...V, y towards the shared O (the
    V-O-V bend in the drawing plane), z = depth. Upright (the framework is seen down the chain, so the
    chain runs vertically here), the shared O pointing right (18:27), so the label sits left of the notch between the
    two octahedra with a short line to it. Turned a little so the faces read as solids; drawn back to front in hofmann's
    style (polyhedra filled with dark edges, metal hidden, O as balls with dark outlines), the shared O larger and last."""
    from scipy.spatial import ConvexHull
    from matplotlib.colors import to_rgb
    A = data["atoms"]
    X0 = np.array([a_["xyz"] for a_ in A], float)
    X = np.c_[X0[:, 1], -X0[:, 0], X0[:, 2]]           # -90 deg about z: chain vertical, shared O on the right
    t, p = np.radians(tilt), np.radians(spin)
    Rx = np.array([[1, 0, 0], [0, np.cos(t), -np.sin(t)], [0, np.sin(t), np.cos(t)]])
    Ry = np.array([[np.cos(p), 0, np.sin(p)], [0, 1, 0], [-np.sin(p), 0, np.cos(p)]])
    X = X @ Ry.T @ Rx.T                                # z towards the viewer after the turn
    light = np.array([-0.4, 0.5, 0.75]); light /= np.linalg.norm(light)
    base = np.array(to_rgb(C_POLY_V))
    items = []                                         # (depth, kind, payload)
    for k in (0, 1):
        idx = [i for i, a_ in enumerate(A) if a_["el"] == "O" and a_["owner"][k]]
        P = X[idx]
        hull = ConvexHull(P)
        c = P.mean(0)
        for tri in hull.simplices:
            V = P[tri]
            n = np.cross(V[1] - V[0], V[2] - V[0]); n /= np.linalg.norm(n)
            if n @ (V.mean(0) - c) < 0:
                n = -n
            shade = 0.75 + 0.25 * max(n @ light, 0)    # gentle, the flat look of the hofmann picture
            col = np.clip(base * shade, 0, 1)
            items.append((V[:, 2].mean() - 0.3 * (n[2] < 0), "face", (V[:, :2], col)))
    for i, a_ in enumerate(A):
        if a_["el"] == "O":
            items.append((X[i, 2] + 0.05, "ball", (X[i, :2], a_["role"] == "mu2")))
    for dep, kind, (xy, extra) in sorted(items, key=lambda r: (r[1] == "ball" and r[2][1], r[0])):   # shared O last
        if kind == "face":
            ax.add_patch(plt.Polygon(xy, closed=True, fc=extra, ec=C_DARK, lw=0.4, alpha=0.9, joinstyle="round"))
        else:
            r = 0.42 if extra else 0.3
            ax.add_patch(plt.Circle(xy, r, fc=C_O, ec=C_DARK, lw=0.6 if extra else 0.35, clip_on=False))
    mu = X[[a_["role"] == "mu2" for a_ in A]][0]
    lo, hi = X[:, :2].min(0) - 0.4, X[:, :2].max(0) + 0.4
    ann = ax.annotate(label, mu[:2], xytext=(lo[0] - 0.5, mu[1]), ha="right", va="center", fontsize=FS, color=C_DARK,
                      annotation_clip=False, arrowprops=dict(arrowstyle="-", lw=0.5, color=C_DARK, shrinkA=1, shrinkB=2.5), zorder=8)
    ax.set_xlim(lo[0], hi[0]); ax.set_ylim(lo[1], hi[1])
    ax.set_aspect("equal"); ax.set_anchor("SW"); ax.axis("off")
    return ann, (hi[0] - lo[0]) / (hi[1] - lo[1])     # the label (it hangs out to the left) and width/height of the drawing


def panel_structures(fig, box, img_mof, imgs, labels, cols, co2, ranks, k=50, name="UiO-66", pores=None, bars_=True, parent=None,
                     parent_name="BDC", node_label=None, node_data=None, chain_pic=None):
    """Top: the made framework and the two replacement linkers (pictures with one label each). Bottom: two bar charts,
    simulated CO2 uptake and rank among the framework's neighbours (log scale, cut-off dashed). Pore openness and
    whether the variants are in the CSD go to the caption and the numbers file. pores = (centres, per_a, lcd) from
    pore_channels() and pore_lcd(): purple discs of the largest cavity diameter behind the framework picture."""
    x0, y0, w, h = box
    # picture row: bottom, height and label position (fractions of the box); without the bar charts (three-panel layout,
    # layout) the pictures take the whole box and the labels sit under them
    py, ph, ly = (0.66, 0.32, 0.64)
    use_parent = (not bars_) and parent is not None and Path(parent).exists()
    # the whole VO6 chain (hofmann, chain_view.py --fig) upright beside the framework, an arrow from
    # a node on its right edge; 20:00: the variants' linkers moved into the row of BDC above the framework
    use_chain = use_parent and chain_pic is not None and Path(chain_pic).exists()
    def geom(i):
        """Picture slot (x, y, width, height) and label anchor (x, y) of picture i, in figure fractions. With the bar
        charts: three slots in a row. Without them (three-panel layout, structures bigger, the
        framework above all): the framework fills the left half, the two variants are stacked on the right."""
        if bars_:
            cx = x0 + 0.345 * i * w
            return cx, y0 + py * h, 0.27 * w, ph * h, cx + 0.135 * w, y0 + ly * h
        # the framework much bigger than the linkers (not to scale), so it takes 60% of the width and
        # is cut to its drawing; the two variants share the narrow right column, their linkers smaller
        if use_chain:
            # so the chain does not crowd the variants: BDC and the two variants' linkers in one row above the
            # framework, each with its label above it; the framework a little wider; the chain alone on its right
            # (linkers larger, chain smaller; framework and chain to the right and a little down,
            # nearer (c)): the framework 0.05w right and 0.05h down, so the row of linkers is taller (0.68-0.94h);
            # BDC is moved over the start of its arrow when the picture is placed (below)
            return {"p": (x0 + 0.22 * w, y0 + 0.68 * h, 0.28 * w, 0.26 * h, x0 + 0.36 * w, y0 + 1.0 * h),
                    0: (x0 + 0.05 * w, y0 + 0.06 * h, 0.64 * w, 0.62 * h, x0 + 0.37 * w, y0 + 0.035 * h),
                    # 20:13: the row shifted left, nearer the panel letter (less empty space top left, room before (c))
                    1: (x0 + 0.395 * w, y0 + 0.68 * h, 0.25 * w, 0.26 * h, x0 + 0.52 * w, y0 + 1.0 * h),
                    2: (x0 + 0.72 * w, y0 + 0.68 * h, 0.26 * w, 0.26 * h, x0 + 0.85 * w, y0 + 1.0 * h)}[i]
        if i == "p":                                    # the framework's own linker, drawn above the framework
            # 17:38: moved left (was 0.13w), so the upright node inset and its label fit between BDC and the right column
            return x0 + 0.09 * w, y0 + 0.77 * h, 0.30 * w, 0.19 * h, x0 + 0.24 * w, y0 + 1.0 * h   # 18:17: up, level with "b"
        if i == 0 and use_parent:                       # the framework below it
            return x0, y0 + 0.11 * h, 0.60 * w, 0.63 * h, x0 + 0.30 * w, y0 + 0.08 * h
        return {0: (x0, y0 + 0.11 * h, 0.60 * w, 0.87 * h, x0 + 0.30 * w, y0 + 0.08 * h),
                1: (x0 + 0.67 * w, y0 + 0.66 * h, 0.30 * w, 0.24 * h, x0 + 0.82 * w, y0 + 0.63 * h),
                2: (x0 + 0.67 * w, y0 + 0.11 * h, 0.30 * w, 0.38 * h, x0 + 0.82 * w, y0 + 0.08 * h)}[i]
    def content(im):                                   # rows/cols that hold the drawing (not white, not transparent)
        a = im[..., :3].min(-1) < 0.97 if im.ndim == 3 else im < 0.97
        if im.ndim == 3 and im.shape[-1] == 4:
            a &= im[..., 3] > 0.05
        r, c = np.where(a)
        return (r.min(), r.max(), c.min(), c.max()) if len(r) else (0, im.shape[0] - 1, 0, im.shape[1] - 1)
    linker_paths = [p for im in imgs[1:] for p in (im if isinstance(im, list) else [im]) if p.exists()]
    if use_parent:
        linker_paths.append(Path(parent))
    # One true scale for the linker pictures ("BDC looks noticeably larger"): xyzrender fits every
    # molecule to its canvas, so each picture is resampled to a common number of pixels per angstrom, read from the
    # xyz file linkers.py writes next to the picture (drawn width / extent of the atom centres along x).
    def px_per_a(path):
        xyz = path.with_suffix(".xyz")
        if not xyz.exists():
            return None
        X = np.array([[float(v) for v in l.split()[1:4]] for l in xyz.read_text().splitlines()[2:] if l.strip()])
        r0, r1, c0, c1 = content(plt.imread(path))
        return (c1 - c0) / max(float(np.ptp(X[:, 0])), 1e-6)
    scales = {p: px_per_a(p) for p in linker_paths}
    target = min([v for v in scales.values() if v], default=None)
    IM = {}
    for p in linker_paths:
        im = plt.imread(p)
        if target and scales[p] and abs(scales[p] / target - 1) > 0.02:
            from scipy.ndimage import zoom
            f = target / scales[p]
            im = np.clip(np.dstack([zoom(im[..., k], f, order=1) for k in range(im.shape[-1])]), 0, 1)
        r0, r1, c0, c1 = content(im); m = 20
        IM[p] = im[max(r0 - m, 0):r1 + m, max(c0 - m, 0):c1 + m]          # cut to the drawing: the axes take its size
    # Every linker picture gets axes proportional to its pixel size, with one inch-per-pixel for all of them, so the
    # linkers share a scale even when two are stacked in one slot (the stacked pair came out at half scale).
    FW, FH = fig.get_size_inches()
    slots = []                                                   # (path, slot width in, slot height in)
    for i_, im_ in enumerate(imgs[1:], start=1):
        ps = im_ if isinstance(im_, list) else [im_]
        _, _, sw_, sh_, _, _ = geom(i_)
        for p in ps:
            if p in IM:
                slots.append((p, sw_ * FW, sh_ / len(ps) * FH))
    if use_parent:
        _, _, sw_, sh_, _, _ = geom("p")
        slots.append((Path(parent), sw_ * FW, sh_ * FH))
    ipp = min([min(sw / IM[p].shape[1], sh / IM[p].shape[0]) for p, sw, sh in slots], default=None)
    def show(rect, path, missing, common=False, discs=None):
        if common and path in IM and ipp:
            Hp, Wp = IM[path].shape[:2]; aw, ah = Wp * ipp / FW, Hp * ipp / FH
            rect = [rect[0] + (rect[2] - aw) / 2, rect[1] + (rect[3] - ah) / 2, aw, ah]
        ax = fig.add_axes(rect); ax.axis("off")
        if path.exists():
            im = IM.get(path)
            r0 = c0 = 0
            if im is None:
                im = plt.imread(path)
                Hf, Wf = im.shape[:2]
                if not bars_:                                               # three-panel layout: the framework cut to its
                    a0, a1, b0, b1 = content(im); mg = 8                    # drawing, so it fills its slot
                    r0, c0 = max(a0 - mg, 0), max(b0 - mg, 0)
                    im = im[r0:min(a1 + mg, Hf - 1) + 1, c0:min(b1 + mg, Wf - 1) + 1]
                    ax.set_anchor("S")                                      # bottom of the slot, just above its label
                crop[path] = (r0, c0, Hf, Wf)
            else:
                Hf, Wf = im.shape[:2]
            if discs:                                                       # white background transparent, pores behind
                im = np.dstack([im[..., :3], np.ones(im.shape[:2])]) if im.shape[-1] == 3 else im.copy()
                im[(im[..., :3] > 0.97).all(-1), 3] = 0
                centres, per_a, lcd = discs                                 # fractions of the uncut picture
                for fx, fy in centres:
                    ax.add_patch(plt.Circle((fx * Wf - 0.5 - c0, fy * Hf - 0.5 - r0), (lcd / 2) * per_a * Wf, fc=C_PORE, ec="none",
                                            alpha=0.35, zorder=0.5))
            ax.imshow(im, zorder=1); ax.set_aspect("equal")
        else:
            ax.text(0.5, 0.5, missing, ha="center", va="center", fontsize=FS, color=C_MID, transform=ax.transAxes)
            ax.add_patch(plt.Rectangle((0, 0), 1, 1, fill=False, ec=C_MID, lw=0.5, ls=":", transform=ax.transAxes))
        return ax
    crop, axes_ = {}, {}
    for i, (img, lab, col) in enumerate(zip(imgs, labels, cols)):
        sx, sy, sw, sh, lx, lyy = geom(i)                   # three pictures; the last label must stay inside 17.1 cm
        if isinstance(img, list):                           # a mixed-linker structure: its linkers stacked in the slot, one scale
            n = len(img)
            for j, p in enumerate(img):
                show([sx, sy + sh * (n - 1 - j) / n, sw, sh / n], p, "picture\n(run linkers.py)", common=True)
        else:
            axes_[i] = show([sx, sy, sw, sh], img, "picture\n(run the scripts)", common=i > 0, discs=pores if i == 0 else None)
        if i == 2 and bars_:                                # last label right-aligned so a long linker name stays on the page
                                                            # (three-panel layout: centred, the gap before the map takes its overhang)
            fig.text(x0 + 0.985 * w, lyy, lab, ha="right", va="top", fontsize=FS, color=col, weight="bold")   # 0.985: PNG <= 2008 px
        else:
            fig.text(lx, lyy, lab, ha="center", va="top", fontsize=FS, color=col, weight="bold")
    if use_parent:                                      # the framework's own linker above it, an arrow from one linker in the picture
        ax_f = axes_.get(0)
        start, node, a_, b_ = None, None, None, None
        if ax_f is not None and img_mof in crop:
            r0, c0, Hf, Wf = crop[img_mof]
            imc = ax_f.get_images()[0].get_array()
            Hc, Wc = imc.shape[:2]
            start = (Wc / 2, Hc * 0.08)                 # fallback: top middle of the framework picture
            if pores and len(pores[0]) >= 2:
                # a linker = an edge of the rhombic net; the middle of the edge between a channel and its diagonal neighbour
                # is the midpoint of the two channel centres. the arrow must not cross a pore or a node,
                # so take an UPPER edge of the top channel nearest the middle (half a diagonal step up from its centre, on
                # the side of the BDC picture): above it there is only free space.
                P = np.array([(fx * Wf - c0, fy * Hf - r0) for fx, fy in pores[0]])
                tol = 0.05 * Hc
                top = P[P[:, 1] <= P[:, 1].min() + tol]
                t = top[np.argmin(np.abs(top[:, 0] - Wc / 2))]
                low = P[P[:, 1] > t[1] + tol]
                if len(low):
                    q = low[np.argmin(np.hypot(*(low - t).T))]
                    a_, b_ = abs(q[0] - t[0]) / 2, abs(q[1] - t[1]) / 2
                    sx_ = -1 if t[0] >= Wc / 2 else 1           # towards the middle, where BDC is drawn
                    start = (t[0] + sx_ * a_, t[1] - b_)
                    # the node: a node of the top row on the far side from the BDC edge, so the two
                    # arrows stay apart; top-row nodes sit two half-steps above a top channel, or four half-steps beside
                    # that point. Straight up from a top-row node there is only free space between its two linker stubs.
                    for cand in ((t[0] - sx_ * 4 * a_, t[1] - 2 * b_), (t[0] + sx_ * 4 * a_, t[1] - 2 * b_)):
                        if 0.06 * Wc < cand[0] < 0.94 * Wc and cand[1] > 0.04 * Hc and abs(cand[0] - start[0]) > 2.5 * a_:
                            node = cand
                            break
                    if use_chain:
                        # a node on the RIGHT edge of the net, as near the middle height as there is one: nodes sit two
                        # half-steps beside or above/below a channel centre; straight right of it there is only free
                        # space between its two right-hand linker stubs
                        C_ = [p_ + d_ for p_ in P for d_ in ((2 * a_, 0), (-2 * a_, 0), (0, 2 * b_), (0, -2 * b_))]
                        C_ = np.array([c_ for c_ in C_ if 0.04 * Wc < c_[0] < 0.97 * Wc and 0.06 * Hc < c_[1] < 0.94 * Hc])
                        if len(C_):
                            edge = C_[C_[:, 0] > C_[:, 0].max() - 0.5 * a_]
                            node = tuple(edge[np.argmin(np.abs(edge[:, 1] - 0.5 * Hc))])
        from matplotlib.patches import ConnectionPatch
        FW, FH = fig.get_size_inches()
        # where the framework picture sits (aspect kept, anchored to the bottom middle of its slot), to put the pictures
        # above the right places
        fx0, fy0, fw0, fh0, _, _ = geom(0)
        if start is not None:
            dw = min(fw0 * FW, fh0 * FH * Wc / Hc) / FW
            xfig = lambda px: fx0 + (fw0 - dw) / 2 + px / Wc * dw
        sx, sy, sw, sh, lx, lyy = geom("p")
        if use_chain and start is not None:            # BDC right above the start of its arrow, clear of the next label
            sx = min(max(xfig(start[0]) - sw / 2, x0), x0 + 0.30 * w - sw / 2)
        ax_p = show([sx, sy, sw, sh], Path(parent), "", common=True)
        pp = ax_p.get_position()
        fig.text(pp.x0 + pp.width / 2, y0 + 1.0 * h, parent_name, ha="center", va="top", fontsize=FS, color=C_DARK, weight="bold")
        if start is not None:
            ax_f.add_patch(plt.Circle(start, 0.045 * Wc, fc="none", ec=C_DARK, lw=1.0, zorder=3))
            fig.add_artist(ConnectionPatch(xyA=start, coordsA=ax_f.transData, xyB=(0.5, 0.0), coordsB=ax_p.transAxes,
                                           arrowstyle="-|>", mutation_scale=9, lw=1.1, color=C_DARK, shrinkA=7,
                                           shrinkB=2, connectionstyle="arc3,rad=-0.15", zorder=6))   # bowed away from the node
        if node is not None and node_label and use_chain:
            imch = plt.imread(chain_pic)
            a0, a1, b0, b1 = content(imch); mg = 6
            imch = imch[max(a0 - mg, 0):a1 + mg + 1, max(b0 - mg, 0):b1 + mg + 1]
            hpx, wpx = imch.shape[:2]
            ax_f.apply_aspect()                                 # the picture's final box, as drawn
            tf = lambda xy: fig.transFigure.inverted().transform(ax_f.transData.transform(xy))
            nfx, nfy = tf(node)
            rfx = tf((node[0] + 0.6 * b_, node[1]))[0]          # right side of the ring
            cw = 0.10 * w; ch = cw * hpx / wpx * FW / FH        # the right side is the chain's alone (20:00); smaller (20:06)
            if ch > 0.40 * h:
                ch = 0.40 * h; cw = ch * wpx / hpx * FH / FW
            # the arrow as long as the BDC one (that runs from its ring, shrunk 7 pt, to the bottom of BDC,
            # shrunk 2 pt), as far as the gap before (c) allows
            L_bdc = 0.07 * w * FW
            if start is not None:
                sf = tf(start); ef = (pp.x0 + pp.width / 2, pp.y0)
                L_bdc = np.hypot((ef[0] - sf[0]) * FW, (ef[1] - sf[1]) * FH) - 9 / 72   # inches, as drawn
            cx0 = min(rfx + (L_bdc + 2 / 72) / FW, x0 + 1.05 * w - cw)
            if cx0 < rfx + (L_bdc + 2 / 72) / FW - 1e-6:
                print("chain: arrow shorter than the BDC one (no more room before panel c)")
            # centred on the node; its label below it; top below the row of linkers
            cy0 = min(max(nfy - ch / 2, y0 + 0.12 * h), y0 + 0.64 * h - ch)
            ax_c = fig.add_axes([cx0, cy0, cw, ch]); ax_c.imshow(imch); ax_c.set_aspect("equal"); ax_c.axis("off")
            fig.text(cx0 + cw / 2, cy0 - 0.012 * h, node_label, ha="center", va="top",
                     fontsize=FS, color=C_DARK, weight="bold", linespacing=1.0)
            ax_f.add_patch(plt.Circle(node, 0.6 * b_, fc="none", ec=C_DARK, lw=1.0, zorder=3))
            yf = float(np.clip((nfy - cy0) / ch, 0.1, 0.9))
            straight = abs(cy0 + yf * ch - nfy) < 0.01 * h
            print(f"chain: {ch / h * 100:.0f}% of the panel height, arrow {(cx0 - rfx) * FW * 2.54:.2f} cm (BDC arrow {L_bdc * 2.54:.2f} cm)"
                  f"{'' if straight else ' (bent: the node is near the top or bottom)'}")
            fig.add_artist(ConnectionPatch(xyA=(node[0] + 0.6 * b_, node[1]), coordsA=ax_f.transData, xyB=(0.0, yf),
                                           coordsB=ax_c.transAxes, arrowstyle="-|>", mutation_scale=9, lw=1.1, color=C_DARK,
                                           shrinkA=0, shrinkB=2, zorder=6, connectionstyle="arc3" if straight else "arc3,rad=0.2"))
        elif node is not None and node_label:
            # the node enlarged from the same picture (hofmann polyhedra), above the node, with its own arrow
            if node_data is not None:
                # side view of one corner connection, so the mu2-O shows: all the space
                # between BDC and the right column, up to under the label
                ax_f.apply_aspect()                            # the picture's final box, as drawn
                nfx = fig.transFigure.inverted().transform(ax_f.transData.transform(node))[0]   # node in figure fractions
                # the arrow leaves the TOP of the ring (straight up, between the node's two upper linker
                # stubs, so it crosses no linker), so the pair sits right above its node; the shared O points right and
                # the label hangs out to the left, into the gap after BDC. Titles level with the panel letter (18:17),
                # the inset as high as they allow, so the arrow is long enough to read.
                ny, nh = y0 + 0.765 * h, 0.175 * h                 # top clear of the label "VO6 chain"
                ax_n = fig.add_axes([0, ny, 0.1, nh])
                ann, asp = draw_corner(ax_n, node_data)
                iw = nh * FH / FW * asp                            # axes as wide as the drawing at this height
                rend = fig.canvas.get_renderer()
                ax_n.set_position([0, ny, iw, nh])
                over = -ann.get_window_extent(rend).x0 / fig.bbox.width   # how far the label hangs out to the left
                lo_x, hi_x = pp.x1 + 0.01 * w + over, x0 + 0.69 * w - iw  # label clear of BDC; pair clear of the right column
                ix = min(max(nfx - iw / 2, lo_x), hi_x)
                if hi_x < lo_x:
                    print("node inset: not enough room between BDC and the right column")
                if abs(ix + iw / 2 - nfx) > 0.01 * w:
                    print(f"node inset: {abs(ix + iw / 2 - nfx) / w * 6.67:.2f} cm beside its node (no room right above it)")
                ax_n.set_position([ix, ny, iw, nh])
            else:
                hw = 0.7 * b_
                ys, xs = int(max(node[1] - hw, 0)), int(max(node[0] - hw, 0))
                sub = imc[ys:int(min(node[1] + hw, Hc)), xs:int(min(node[0] + hw, Wc))]
                iw = 0.17 * w
                ix = min(max(xfig(node[0]) - iw / 2, pp.x1 + 0.02 * w), x0 + 0.64 * w - iw)   # clear of BDC and the right column
                ny = y0 + 0.75 * h
                ax_n = fig.add_axes([ix, ny, iw, 0.155 * h])   # top clear of its label
                ax_n.imshow(sub, zorder=1); ax_n.set_aspect("equal"); ax_n.set_anchor("S"); ax_n.axis("off")
            fig.text(ix + iw / 2, y0 + 1.0 * h, node_label, ha="center", va="top", fontsize=FS, color=C_DARK, weight="bold")
            ax_f.add_patch(plt.Circle(node, 0.6 * b_, fc="none", ec=C_DARK, lw=1.0, zorder=3))
            ntop = (node[0], node[1] - 0.6 * b_)                # top of the ring (image rows run downwards)
            ax_f.apply_aspect()
            ttop = fig.transFigure.inverted().transform(ax_f.transData.transform(ntop))
            dx = ix + iw / 2 - ttop[0]
            print(f"node arrow: {(ny - ttop[1]) * FH * 2.54:.2f} cm tall")
            # straight up when the pair is above its node; otherwise it leaves the ring vertically and bends over
            cs = "arc3" if abs(dx) < 0.01 * w else f"angle3,angleA=90,angleB={0 if dx > 0 else 180}"
            fig.add_artist(ConnectionPatch(xyA=ntop, coordsA=ax_f.transData, xyB=(0.5, 0.0),
                                           coordsB=ax_n.transAxes, arrowstyle="-|>", mutation_scale=9, lw=1.1, color=C_DARK,
                                           shrinkA=0, shrinkB=3, zorder=6, connectionstyle=cs))
    def bars(rect, vals, title, log=False, cut=None, ylim=None, cutlab="cut-off"):
        ax = fig.add_axes(rect)
        x = np.arange(len(vals))
        ax.bar(x, [v if v > 0 else 0 for v in vals], 0.62, color=cols[-len(vals):], lw=0, bottom=1 if log else 0)
        ax.set_xticks(x); ax.set_xticklabels([])                      # colours tie the bars to the pictures above; no value labels
        ax.set_ylabel(title, fontsize=FS, color=C_DARK, labelpad=2)   # axis label, not a title
        if log:
            top_ = max(vals) * 3
            ax.set_yscale("log"); ax.set_ylim(1, top_)
            ticks = [10 ** k for k in range(0, int(np.log10(top_)) + 1)]
            if cut is not None:                       # the cut-off is a tick; the tick nearest to it is dropped
                ticks = sorted({cut, *[t for t in ticks if abs(np.log10(t) - np.log10(cut)) > 0.45]})
            ax.set_yticks(ticks); ax.set_yticklabels([f"{t:,.0f}" for t in ticks]); ax.minorticks_off()
        elif ylim:
            ax.set_ylim(*ylim)
        elif cut is not None:                         # linear position chart: 0 .. a little above the bars and the cut-off
            top_ = max(max(vals), cut) * 1.15
            ax.set_ylim(0, top_)
            ticks = [t for t in ax.get_yticks() if 0 <= t <= top_ and abs(t - cut) > 0.18 * top_] + [cut]
            ax.set_yticks(sorted(ticks))
        else:
            ax.set_ylim(0, max(max(vals) * 1.3, 4.4)); ax.set_yticks([0, 2, 4] if max(vals) < 5 else ax.get_yticks()[:-1])
        if cut is not None:                           # the cut-off is a dashed line at a numbered tick; the caption names it
            ax.axhline(cut, color=C_DARK, lw=0.6, ls=(0, (3, 2)))
            ax.set_yticklabels([f"{t:,.0f}" for t in ax.get_yticks()])
        ax.tick_params(axis="y", labelsize=FS, width=0.6, length=2); ax.tick_params(axis="x", length=0)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        return ax
    if not bars_:                                     # uptakes and positions are in the text and in the map
        return
    bars([x0 + 0.14 * w, y0 + 0.06 * h, 0.30 * w, 0.36 * h], co2, "CO$_2$ (mmol g$^{-1}$)")      # "simulated" in the caption: the label must fit the axis height
    bars([x0 + 0.68 * w, y0 + 0.06 * h, 0.30 * w, 0.36 * h], ranks, "position (1 = nearest)", cut=k)   # linear


def measured_ratios(nist):
    out = []
    for fw, (parent, groups) in MEASURED.items():
        p = nist[nist.material.isin(parent)]["q_0.15bar"].dropna()
        if p.empty:
            continue
        for g, names in groups.items():
            for name in names:                       # one marker per material name: names are not pooled
                q = nist[nist.material == name]
                v = q["q_0.15bar"].dropna()
                if len(v):
                    out.append(dict(framework=fw, group=g, ratio=float(v.median() / p.median()), isotherms=len(v),
                                    papers=q.paper_doi[q["q_0.15bar"].notna()].nunique(), parent_isotherms=len(p),
                                    parent_q=float(p.median()), q=float(v.median()), names=name))
    return pd.DataFrame(out)


def panel_groups(ax, D, M, fam=(), name="the framework", marks="series"):
    """Simulated ratio of every decorated candidate per decoration, with the median and the measured NIST ratios.
    Colours as in (d): teal = the example framework (fam = its refcodes) with the same linker
    decorated, grey = frameworks of different chemistry."""
    rows = [r for r in ROWS if (D.type == r).sum() >= 4]
    rows = sorted(rows, key=lambda r: -float(D.ratio[D.type == r].median()))   # highest median first
    rng = np.random.default_rng(3)
    for k, r in enumerate(rows):
        sub = D[D.type == r]; v = sub.ratio.to_numpy(); y = k + rng.uniform(-0.18, 0.18, len(v))
        mk = (sub.refcode.map(lambda rc: SIM_MARK.get(rc, ("o", ""))[0]) if marks == "series"
              else pd.Series("o", index=sub.index)).to_numpy()
        ex = sub.refcode.isin(list(fam)).to_numpy() if len(fam) else np.zeros(len(v), bool)
        for m_ in set(mk):                                             # grey, one scatter per marker shape
            sel = (mk == m_) & ~ex
            if sel.any():
                ax.scatter(v[sel], y[sel], s=7 * AREA[m_], marker=m_, color=C_MID, lw=0, alpha=0.8, zorder=2)
        for m_ in set(mk[ex]):                                         # teal: the example framework
            sel = (mk == m_) & ex
            ax.scatter(v[sel], y[sel], s=7 * AREA[m_], marker=m_, color=C_DEC, lw=0, zorder=3)   # one size for all simulated
        ax.plot([np.median(v)] * 2, [k - 0.32, k + 0.32], color=C_DARK, lw=1.2, zorder=3)
        for j, m in enumerate(M[M.group == r].itertuples()):
            ax.scatter(m.ratio, k + 0.0, s=13 * AREA[MARK[m.framework]], marker=MARK[m.framework], color=C_EXP, ec="white",
                       lw=0.4, zorder=4)
    ax.axvline(1, color=C_MID, lw=0.6, ls=(0, (3, 2)), zorder=1)
    ax.set_xscale("log"); ax.set_xlim(0.1, 10)
    ax.set_xticks([0.1, 0.3, 1, 3, 10]); ax.set_xticklabels(["0.1", "0.3", "1", "3", "10"])
    ax.set_yticks(range(len(rows))); ax.set_yticklabels([SHORT.get(r, r) for r in rows], fontsize=FS)
    ax.set_ylim(len(rows) - 0.4, -0.6); ax.tick_params(axis="y", length=0)
    ax.set_xlabel("CO$_2$ uptake, same linker functionalised / parent")   # the class name of (d), so (c) reads as its teal class
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ms = lambda m_, base: base * AREA[m_] ** 0.5                          # legend marker size (points, not area)
    h = []
    if len(fam) and D.refcode.isin(list(fam)).any():                  # simulated: the example framework (teal) ...
        mk_ex = SIM_MARK.get(fam[0], ("o", ""))[0] if marks == "series" else "o"
        h.append(plt.Line2D([], [], ls="", marker=mk_ex, ms=ms(mk_ex, 3.2), color=C_DEC, label=f"{name}"))
    if marks == "series":                                              # ... then the other frameworks (grey), by marker
        seen = []
        for rc in D[~D.refcode.isin(list(fam))].refcode:
            m_, lab = SIM_MARK.get(rc, ("o", "other frameworks"))
            if (m_, lab) not in seen:
                seen.append((m_, lab))
        seen.sort(key=lambda t: (t[0] == "o", t[1]))
        h += [plt.Line2D([], [], ls="", marker=m_, ms=ms(m_, 3.2), color=C_MID, label=lab) for m_, lab in seen]
    else:
        h.insert(0, plt.Line2D([], [], ls="", marker="o", ms=3.2, color=C_MID, label="different chemistry"))
    h += [plt.Line2D([], [], ls="-", color=C_DARK, lw=1.2, label="median of simulated")]
    h += [plt.Line2D([], [], ls="", marker=MARK[f], ms=ms(MARK[f], 3.8), color=C_EXP, mec="white", mew=0.4,
                     label=f"measured, {f} series") for f in MARK if f in set(M.framework)]
    ax.legend(handles=h, loc="lower left", bbox_to_anchor=(-0.02, 1.0), ncol=2, frameon=False, fontsize=FS, handlelength=1.0,
              borderaxespad=0.1, labelspacing=0.3, columnspacing=1.0, handletextpad=0.3)
    return rows


DECORATED = ["substituents on same linker", "ring fused onto same linker"]


def knee(F):
    """The point of a Pareto front farthest from the chord between its ends, in log-log coordinates."""
    if len(F) < 3:
        return F.iloc[-1]
    X = np.log10(F[["x", "co2"]].to_numpy(float)); a_, b_ = X[0], X[-1]; d = b_ - a_; d /= np.linalg.norm(d)
    off = (X - a_) - np.outer((X - a_) @ d, d); dist = np.hypot(off[:, 0], off[:, 1]) * np.sign(off[:, 1])
    return F.iloc[int(np.argmax(dist))]


def pareto(D):
    """Rows with no other row both closer (smaller x) and higher (larger simulated uptake)."""
    D = D.sort_values(["x", "co2"], ascending=[True, False])
    return D[D.co2 > D.co2.cummax().shift(fill_value=-np.inf)]


def near_table(G, NN, fam=()):
    """One table of the structures near the example framework: its linker variants (candidates.csv) and the k nearest
    structures of any chemistry (nearest_k.csv). Columns: entry, x (distance when written, else rank), ratio, co2,
    df, open, cls (decorated | backbone | other | same | made), part (part of the linker replaced), unmade.
    fam: the framework's CSD refcodes; its other ARC-MOF records (same_chemistry flag, or a CSD refcode of the
    family) are classed "same"."""
    g = G[G.co2_candidate.notna() & G.co2_anchor.notna()].copy()
    use_dist = "dist_block" in g.columns and g.dist_block.notna().any()
    g["x"] = g.dist_block if use_dist else g.rank_block
    g["ratio"] = g.co2_candidate / g.co2_anchor
    g["cls"] = np.where(g.kind.isin(DECORATED) | g.kind.eq("mixed linkers, decorated"), "decorated",
                        np.where(g.kind.isin(["different backbone", "mixed linkers, new backbone"]), "backbone", "other"))
    g["part"] = g.replacement.eq("part") if "replacement" in g.columns else False
    hits = pd.to_numeric(g.csd_hits, errors="coerce")
    g["unmade"] = hits.isna() | (hits == 0)                 # unsearched counts as unmade until csd_not_made.py runs
    g["open"] = g.pores_open.map(lambda v: v is True or v == "True") if "pores_open" in g.columns else True
    g["co2"] = g.co2_candidate; g["df"] = g.df_candidate if "df_candidate" in g.columns else np.nan
    cols = ["entry", "x", "ratio", "co2", "df", "open", "cls", "part", "unmade", "route", "by", "replaced", "kind", "type", "rank_block"]
    T = g[cols].copy(); T["from"] = "variant"
    cut = float(g.cutk_block.dropna().iloc[0]) if use_dist and "cutk_block" in g.columns and g.cutk_block.notna().any() else None
    if NN is not None and len(NN):
        n = NN[~NN.linker_variant.astype(bool) & NN.ratio.notna()].copy()
        if "same_chemistry" not in n.columns:
            n["same_chemistry"] = False
        n["x"] = n.dist_block if use_dist else n["rank"]
        same = n.same_chemistry.astype(bool)
        if "csd_refcode" in n.columns and len(fam):
            same = same | n.csd_refcode.astype(str).str[:6].isin(list(fam))
        n["cls"] = np.where(same, "same", np.where(n.experimental.astype(bool), "made", "other"))
        n["part"] = False; n["unmade"] = ~n.experimental.astype(bool); n["open"] = n.pores_open.astype(bool)
        n["co2"] = n.co2_uptake; n["entry"] = n.neighbour; n["rank_block"] = n["rank"]
        for col in ("route", "by", "replaced", "kind", "type"):
            n[col] = None
        n["from"] = "nearest"
        T = pd.concat([T, n[cols + ["from"]]], ignore_index=True)
    T = T[T.x.notna() & (T.x > 0)]
    return T, use_dist, cut


def panel_near(ax, T, ref, cut, use_dist, marked=(), ratio=1.5, front=None, front_label="Pareto front, unmade", name="the framework",
               short=False, ylo_min=None, clean=False):
    """No projection: every structure of near_table() placed by its distance (or position) from the framework in the
    block-weighted descriptor space against its simulated CO2 uptake in mmol/g (ref = uptake of the framework's main
    record, thin line; dashed = 1.5x; light band = the framework's own records). Dotted: Pareto front of
    the unmade structures with open pores. Dashed: the window (k nearest) and the 1.5x line."""
    pool = T[T.unmade & T.open & (T.cls != "same")]
    P = front if front is not None else (pareto(pool) if len(pool) else pool)   # the front the Pareto pick is taken from
    global N_BELOW
    N_BELOW = None
    if clean:                                                # aggregates for the run log
        c = pd.to_numeric(T.co2, errors="coerce")
        for k, g in [("all", T)] + list(T.groupby("cls")):
            v = pd.to_numeric(g.co2, errors="coerce")
            print(f"panel c {k}: n {len(g)}, missing {v.isna().sum()}, zero {(v == 0).sum()}, <0.001 {(v < 0.001).sum()}, "
                  f"<0.01 {(v < 0.01).sum()}, <0.05 {(v < 0.05).sum()}, <0.1 {(v < 0.1).sum()}")
        low = T[c < 0.05]
        print("panel c <0.05: largest free sphere < 3.3 A:", int((pd.to_numeric(low.df, errors='coerce') < 3.3).sum()), "of", len(low))
        print("panel c lowest 25 uptakes:", ", ".join(f"{x:.3g}" for x in sorted(c.dropna())[:25]))
    if ylo_min is not None:                                  # no uptake = not drawn
        keep = pd.to_numeric(T.co2, errors="coerce") >= ylo_min
        N_BELOW = int((~keep).sum())
        global N_CLOSED
        N_CLOSED = int((pd.to_numeric(T.df[~keep], errors="coerce") < 3.3).sum())
        print("panel c not drawn per class:", T.cls[~keep].value_counts().to_dict(),
              "| entries:", ", ".join(sorted(T.entry[~keep].astype(str))))
        T = T[keep]
    xlo, xhi, yhi = min(cut, T.x.min()) / 2.5, T.x.max() * 1.5, T.co2.max() * 1.9
    ylo = T.co2.min() / 1.4 if ylo_min is None else ylo_min
    ax.fill_between([xlo, cut], ref * ratio, yhi, color=C_EXP, alpha=0.10, lw=0)
    # the framework's other records are the red triangles (legend); no band: after the MOFid run they reach the window edge
    ax.text(xlo * 1.4, yhi / 1.15, "near and\nclearly higher", ha="left", va="top", fontsize=FS, color=C_EXP)
    ax.axvline(cut, color=C_DARK, lw=0.6, ls=(0, (3, 2))); ax.axhline(ref * ratio, color=C_DARK, lw=0.6, ls=(0, (3, 2)))
    ax.axhline(ref, color=C_MID, lw=0.5)
    if clean and globals().get('_BAND'):
        ax.axhspan(*_BAND, color=C_MID, alpha=0.12, lw=0, zorder=0.2)
    ax.plot([], [], color=C_MID, lw=0.5, label="made framework")
    if not short:                                            # short legend: the dashed lines, the grey points of
        ax.plot([], [], color=C_DARK, lw=0.6, ls=(0, (3, 2)), label=f"{ratio:g}× made framework")   # other chemistry and the rings go to the caption
    # three classes: the same linker decorated or slightly modified; different linker(s), mixtures
    # included; different chemistry (another node or metal; made = squares, hypothetical = dots, one legend entry).
    # Short labels, the caption spells them out (the long ones ran into the legend of (c)).
    sty = {"backbone": (C_BACK, 7, "different linker(s)", 2), "decorated": (C_DEC, 13, "same linker, functionalised", 3),
           "other": (C_MID, 8, "different chemistry", 2), "made": (C_MID, 12, "different chemistry", 2),
           "same": (C_EXP, 14, f"other records of {name}", 2)}
    for cls, (col, sz, lab, z) in sty.items():
        # short legend: partial replacements are drawn filled like the rest of their class, so there are
        # two linker colours only (teal = same linker, decorated or not; purple = different linker(s), partial included)
        X = T[(T.cls == cls) & ~T.part] if not short else T[T.cls == cls]
        mk = "s" if cls == "made" else ("^" if cls == "same" else "o")
        Xp = T[(T.cls == cls) & T.part] if not short else T.iloc[:0]
        if len(X) + len(Xp) == 0:                        # no legend entry for a class with no point (other chemistry)
            continue
        if short and cls in ("other", "made"):
            lab = "_nolegend_" if not clean else {"made": "another node or metal, made", "other": "another node or metal"}[cls]
        s_, al_ = (sty["decorated"][1], 0.75) if clean and cls == "backbone" else (sz, 0.65 if sz < 10 else 0.85)   # clean: same size as teal
        z_ = 1 if clean and cls == "backbone" else z           # clean: the purple cloud under every other series
        ax.scatter(X.x, X.co2, s=s_, marker=mk, color=col, ec="white" if sz > 10 and cls == "decorated" else "none",
                   lw=0 if clean and cls == "backbone" else 0.3, alpha=al_, label=lab, zorder=z_, rasterized=sz < 10)
        ax.scatter(Xp.x, Xp.co2, s=sz + 6, facecolor="none", ec=col, lw=0.7, zorder=z + 1)
    if T.part.any() and not short:                            # short legend: merged into the classes
        ax.scatter([], [], s=16, facecolor="none", ec=C_DARK, lw=0.7, label="part of linker replaced")
    if len(P) > 1:
        ax.step(P.x, P.co2, where="post", color=C_DARK, lw=1.1, ls=(0, (1, 1.2)), zorder=3.5, label=front_label)   # above the points
    _seen = []
    for entry, text, (tx, ty, ha) in marked:                 # text in a free corner (axes fraction), a thin line to the point
        b = T[T.entry == entry]
        if not len(b):
            continue
        bx, by = float(b.x.iloc[0]), float(b.co2.iloc[0])
        tc, ap_kw = "axes fraction", {}
        if clean:                                            # empty space left of the window
            tc, ha = "data", "left"
            if "already made" in text:                       # in the shaded region, below "near and clearly higher"
                tx, ty = xlo * 1.4, (ref * ratio * yhi / 1.15 / 2.2) ** 0.5
            else:                                            # below the solid line of the made framework
                tx, ty = xlo * 1.4, ref / (3.2 if not _seen else 7.0); _seen.append(1)
            text = text.replace("clearly higher, ", "clearly higher,\n")
            if "already made" not in text:                   # up from the label, then across: clear of the red triangles
                ap_kw = dict(relpos=(1, 1), connectionstyle="angle,angleA=90,angleB=0,rad=0")
        ax.scatter(bx, by, s=45, facecolor="none", ec=C_DARK, lw=0.9, zorder=5)
        ax.annotate(text, (bx, by), xytext=(tx, ty), textcoords=tc, ha=ha, va="center", fontsize=FS, color=C_DARK,
                    arrowprops=dict(arrowstyle="-", lw=0.5, color=C_DARK, **ap_kw),   # no white box behind the labels
                    zorder=6)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlim(xlo, xhi); ax.set_ylim(ylo, yhi)
    yt = [t for t in (0.1, 0.3, 1, 3, 10) if ylo <= t <= yhi]
    ax.set_yticks(yt); ax.set_yticklabels([f"{t:g}" for t in yt]); ax.minorticks_off()
    if use_dist:
        xt = [t for t in (0.01, 0.03, 0.1, 0.3, 1, 3, 10) if xlo <= t <= xhi]
        ax.set_xticks(xt); ax.set_xticklabels([f"{t:g}" for t in xt])
        ax.set_xlabel("distance from the made framework in descriptor space")
    else:
        xt = [10 ** i for i in range(int(np.ceil(np.log10(xlo))), int(np.log10(xhi)) + 1)]
        ax.set_xticks(xt); ax.set_xticklabels([f"{t:,}" for t in xt])
        ax.set_xlabel("position among the neighbours of the made framework\n(ARC-MOF sorted by descriptor distance, 1 = nearest)")
    ax.set_ylabel("simulated CO$_2$ uptake (mmol g$^{-1}$)")
    ax.tick_params(labelsize=FS, width=0.6, length=2)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    H, Lb = ax.get_legend_handles_labels()
    # the two lines first, then the markers. ncol=2 fills column by column, so the row-major
    # reading order (lines in the top row, markers below) is split into the two columns here.
    from matplotlib.lines import Line2D
    is_line = lambda h: isinstance(h, Line2D) and str(h.get_marker()) in ("", "None")
    rowmajor = [l for l, h in zip(Lb, H) if is_line(h)] + [l for l, h in zip(Lb, H) if not is_line(h)]
    rowmajor = list(dict.fromkeys(rowmajor))                 # one entry per label (made and hypothetical other chemistry share one)
    order = rowmajor[0::2] + rowmajor[1::2]
    hl = dict(zip(Lb, H))
    leg = ax.legend([hl[l] for l in order], order, loc="lower right", bbox_to_anchor=(1.0, 1.0), ncol=2, frameon=False, fontsize=FS,
              handletextpad=0.2, borderaxespad=0.2, columnspacing=1.0)
    if clean:                                                # legend markers opaque although the cloud is light
        for h in getattr(leg, "legend_handles", getattr(leg, "legendHandles", [])):
            h.set_alpha(1)
            if hasattr(h, "get_sizes") and len(h.get_sizes()) and h.get_sizes()[0] < 7:
                h.set_sizes([7])   # bound to the right axis edge: the long entries pushed the PNG to 2018 px
    return P


def describe(r, name):
    """Short label, colour and picture file for a selected structure (row of near_table)."""
    slug = re.sub(r"[^A-Za-z0-9]+", "_", str(r.entry)).strip("_")
    col = {"decorated": C_DEC, "backbone": C_BACK}.get(r.cls, C_MID)
    if r["from"] == "variant":
        tok = str(r.by)
        if r.route == "DB1 name":
            lab, smi, pic = TOKEN_NAME.get(tok, tok), None, HERE / f"linker_{tok}.png"
        elif "; " in tok:                                # mixed linkers: one label line and one picture per new linker
            toks = tok.split("; ")
            lab = "\n+ ".join(smiles_name(t) or "new linker" for t in toks)
            smi = toks; pic = [HERE / f"linker_{slug}_{i + 1}.png" for i in range(len(toks))]
        else:
            lab = smiles_name(tok) or (f"{r.type} on BDC" if r.cls == "decorated" and isinstance(r.type, str) else "new linker")
            smi, pic = tok, HERE / f"linker_{slug}.png"
        if r.part:
            lab += f"\n(part of the {TOKEN_NAME.get(str(r.replaced)) or smiles_name(str(r.replaced)) or 'original linker'})"
        if isinstance(pic, list):
            return dict(entry=r.entry, label="+ " + lab, colour=col, picture=str(pic[0]), pictures=[str(p) for p in pic], smiles=smi, kind=r.cls)
        return dict(entry=r.entry, label="+ " + lab, colour=col, picture=str(pic), smiles=smi, kind=r.cls)
    short = re.sub(r"^DB\d+-", "", str(r.entry)); short = re.sub(r"hypotheticalMOF_(\d+).*", r"hMOF \1", short)
    short = OTHER_LABEL.get(str(r.entry), short)
    pics = [str(HERE / f"linker_{t}.png") for t in OTHER_LINKERS.get(str(r.entry), [])]
    return dict(entry=r.entry, label=short, colour=col, picture=str(STACK / "results/structures" / f"{slug}_hofmann.png"),
                pictures=pics or None, smiles=None, kind="other")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    R = STACK / "results"
    ap.add_argument("--realised", type=Path, default=R / "realised_hyp")
    ap.add_argument("--candidates", type=Path, help="folder of another recommend.py run to read candidates.csv, anchors_evidence.csv, "
                    "nearest_k.csv and anchor_records.csv from (e.g. results/realised_hyp_maponly, --near-spaces block); "
                    "summary.md, ties.csv and functionalisation/ stay in --realised (default: --realised)")
    ap.add_argument("--nist", type=Path, default=R / "nist/co2_uptake_per_isotherm.csv")
    ap.add_argument("--mof-picture", type=Path, help="framework picture (default results/structures/<example>)")
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--name", default="fig6")
    ap.add_argument("--layout", choices=["three", "four"], default="three",
                    help="three (default) = (a) cascade, (b) the three structures "
                         "without bar charts, (c) the map; the added-groups panel goes to an ESI figure (--si-name), text 8 pt, shorter "
                         "labels and legend; four = the earlier figure with (c) added groups and (d) map, text 7 pt")
    ap.add_argument("--no-node", action="store_true", help="three-panel layout: no enlarged node and arrow in (b)")
    ap.add_argument("--no-parent", action="store_true", help="three-panel layout: no BDC picture and arrow above the framework in (b)")
    ap.add_argument("--node-style", choices=["chain", "corner"], default="chain",
                    help="(b) node: chain (default) = the whole VO6 chain upright beside the framework, from "
                         "chain_view.py --fig (results/structures/chain/<CIF name>_chain_fig.png); corner = two octahedra above "
                         "a top node (node_corner.py). Falls back to corner, then to a cut from the framework picture, when the "
                         "files are missing")
    ap.add_argument("--node-json", type=Path, help="side view of one corner connection of the chain for (b), from node_corner.py "
                    "(default results/structures/<CIF name>_node.json; without it the node is cut from the framework picture)")
    ap.add_argument("--b-names", action="store_true", help="three-panel layout: linker names under the pictures of (b) (default: caption)")
    ap.add_argument("--si-name", default="si_fig3", help="ESI figure of the added groups (three-panel layout only)")
    ap.add_argument("--si-out", type=Path, default=HERE.parent / "si_fig3", help="folder for the ESI figure of the added groups")
    ap.add_argument("--example", choices=list(EXAMPLES), default="mil47", help="framework of panels (b) and (d)")
    ap.add_argument("--window", type=int, default=100, help="the k nearest structures that count as near (100)")
    ap.add_argument("--pick", nargs=2, metavar="ENTRY", help="override the two selected structures (ARC-MOF names)")
    ap.add_argument("--marks", choices=["plain", "series"], default="series",
                    help="(c): series = simulated points take the "
                         "marker of the measured series of the same framework (MOF-5 triangles, UiO-66 diamonds, MIL-47(V) squares); "
                         "plain = circles as in the 16:15 run")
    ap.add_argument("--count", choices=["structures", "entries"], default="structures",
                    help="panel (a) counts distinct hypothetical structures and made frameworks (default; a "
                         "structure passes a step when it passes from at least one record of its framework) or entries = "
                         "(CSD record, structure) pairs as in the earlier version")
    ap.add_argument("--funnel", choices=["cascade", "funnel"], default="cascade",
                    help="panel (a): cascade = bars on a log axis with the removed counts; funnel = the schematic funnel")
    ap.add_argument("--pick1", choices=["best-window", "made-c3"], default="made-c3",
                    help="first pick: made-c3 = the nearest own variant that is clearly higher and "
                         "already in the CSD, next to the unmade second pick; best-window = best simulated uptake among the "
                         "100 nearest unmade open-pore structures (the earlier rule)")
    ap.add_argument("--pick2", choices=["nearest-c3", "knee", "highest"], default="nearest-c3",
                    help="second pick among the framework's own unmade open-pore variants: nearest one passing C3 (>= 1.5x and "
                         "+0.5 mmol/g over its reference; the default), knee of their Pareto front, or highest uptake")
    ap.add_argument("--core-csv", type=Path, help="CoRE MOF 2019 table for the pore discs (default: the earlier copy)")
    ap.add_argument("--lcd", type=float, help="largest cavity diameter (A) for the pore discs (default: frozen CoRE MOF 2019 table)")
    ap.add_argument("--no-pores", action="store_true", help="no pore discs on the framework picture")
    ap.add_argument("--front", choices=["auto", "show"], default="auto",
                    help="(d): auto = the Pareto front is drawn only with --pick2 knee; show = draw the front of the framework's open-pore variants, "
                         "made or not (dotted step above the points), with any picks")
    ap.add_argument("--pareto-pool", choices=["variants", "all"], default="variants",
                    help="front for the Pareto pick: the framework's own linker variants or every unmade structure")
    a = ap.parse_args()
    RH = a.realised
    RC = a.candidates or RH                                   # candidates folder (--candidates)
    EX = EXAMPLES[a.example]
    if a.mof_picture is None:
        a.mof_picture = R / "structures" / EX["picture"]
    chain_pic = R / "structures/chain" / f"{Path(EX.get('cif', 'none')).stem}_chain_fig.png"
    if a.node_style == "chain":
        print(f"node: {'whole chain from ' + str(chain_pic) if chain_pic.exists() else 'no ' + str(chain_pic) + ' (run chain_view.py --fig), using the corner view'}")
    nj = a.node_json or (R / "structures" / f"{Path(EX.get('cif', 'none')).stem}_node.json")
    node_data = None
    if nj.exists():
        import json
        node_data = json.loads(nj.read_text())
        print(f"node: side view of one corner connection from {nj} ({node_data['metal']}-O-{node_data['metal']} {node_data['angle']:.0f} deg)")

    # ---- numbers
    hyp_total = int(re.search(r"\| \*\*all\*\* \| ([\d,]+) \|", (RH / "summary.md").read_text(encoding="utf-8")).group(1).replace(",", ""))
    T = pd.read_csv(RH / "ties.csv", dtype=str, keep_default_na=False)
    M_ = T[T.tie.isin(["exact copy", "version"])]
    E = pd.read_csv(RC / "anchors_evidence.csv")
    c = pd.read_csv(RC / "candidates.csv")
    k = pd.read_csv(RH / "functionalisation/kinds.csv")
    c = c.merge(k[["refcode", "source", "entry", "kind", "type", "ratio"]], on=["refcode", "source", "entry"], how="left")
    comparable = c.co2_candidate.notna() & c.co2_anchor.notna()
    c3 = c[c.C3 == True]
    c3u = c[c.C3_uptake_only == True] if "C3_uptake_only" in c.columns else None     # before the open-pore test
    dec = c3[c3.kind.isin(["substituents on same linker", "ring fused onto same linker"])]
    notcsd = dec[pd.to_numeric(dec.csd_hits, errors="coerce") == 0]          # decorated subset (numbers file, panel c)
    c3hits = pd.to_numeric(c3.csd_hits, errors="coerce")
    notcsd_all = c3[c3hits == 0]                                              # every C3 candidate searched
    unsearched = int(c3hits.isna().sum())                                     # csd_not_made.py --set c3 not rerun
    near_all = notcsd_all[notcsd_all.C2_near == True]                         # within the window under all three weightings
    near = notcsd[notcsd.C2_near == True]
    c1_all = E[E.C1 == True]
    c1 = c1_all[c1_all.refcode.isin(c.refcode)]                 # funnel: C1 among the entries with known building blocks
    c1_names = sorted({n.split(";")[0].strip() for n in c1.names.dropna()})
    c1_rule = str(E.C1_rule.iloc[0]) if "C1_rule" in E.columns else "both"
    c1_label = {"either": "measured stability or CO$_2$", "both": f"measured stability and CO$_2$ ({', '.join(c1_names)})",
                "co2": "measured CO$_2$", "stability": "measured stability"}[c1_rule]
    # Frameworks: CSD records joined through the hypothetical structures they match (WIDQEG and JUMCOL are both MIL-47(V),
    # RUBTAK01 and RUBTAK03 both UiO-66): connected components of the record-structure matches in ties.csv.
    parent = {}
    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for r_ in M_.itertuples():
        parent[find(("r", r_.refcode))] = find(("e", r_.source, r_.entry))
    # records of one framework have the same chemistry: same metal and the same own linker(s) (candidates.csv columns
    # metals and replaced). RUBTAK01 and RUBTAK03 match different hypotheticals, and WIDQEG and JUMCOL got different
    # CrystalNets nets, so neither the matches nor the candidate sets join them; the chemistry does. (The candidate-set
    # rule tried first joined frameworks that merely share node and net, e.g. two Cu paddlewheel tbo frameworks.)
    chem = c.dropna(subset=["metals", "replaced"]).groupby("refcode").apply(lambda g: (str(g.metals.iloc[0]), str(g.replaced.iloc[0])))
    for _, grp in chem.reset_index().groupby(0):
        for r_ in grp.refcode.iloc[1:]:
            parent[find(("r", r_))] = find(("r", grp.refcode.iloc[0]))
    fid = {r_: _RELFW.get(str(r_).upper(), r_) for r_ in set(M_.refcode) | set(c.refcode)}   # release framework ids
    n_fw = lambda refcodes: len({fid[r_] for r_ in set(refcodes) if r_ in fid})      # frameworks among a set of records
    n_st = lambda df: int(df.entry.nunique())                                       # distinct hypothetical structures
    cnt = (lambda df: n_st(df)) if a.count == "structures" else (lambda df: len(df))
    c3_first = c3u if c3u is not None else c3
    _c1r = set(c1.refcode)                                       # variants of C1 anchors only, from the C1 row down
    _k = lambda df: df[df.refcode.isin(_c1r)]
    _cc = _k(c)
    _near = _k(c3)[_k(c3).C2_near == True]
    _near_nc = _near[pd.to_numeric(_near.csd_hits, errors="coerce") == 0]
    print(f"funnel (C1 anchors): near {_near.entry.nunique()}, not in the CSD {_near_nc.entry.nunique()}; unsearched among near {int(pd.to_numeric(_near.csd_hits, errors='coerce').isna().sum())}")
    steps = [("Made hypotheticals", None, None, None),
             (None, hyp_total, "hypothetical structures", C_HYP),
             (None, n_st(M_) if a.count == "structures" else len(M_), "match a made framework", C_HYP),   # CSD-entry count -> caption
             (None, n_fw(c.refcode) if a.count == "structures" else c.refcode.nunique(), "building blocks known", C_HYP),
             (None, n_fw(c1.refcode) if a.count == "structures" else c1.refcode.nunique(), c1_label, C_EXP),
             ("Variants of the made frameworks", None, None, None),
             (None, cnt(_cc), "linker replaced, fully or in part", C_HYP),
             (None, cnt(_cc[comparable.loc[_cc.index]]), "comparable simulated CO$_2$", C_HYP),
             *([(None, cnt(_k(c3u)), "clearly higher uptake (≥1.5×)", C_HYP)] if c3u is not None else []),
             (None, cnt(_k(c3)), "pores open to CO$_2$" if c3u is not None else "clearly higher uptake (≥1.5×)", C_HYP),
             (None, cnt(_near), f"among the {a.window} nearest", C_HYP),
             (None, cnt(_near_nc), "not in the CSD", C_DEC)]      # = all four when the framework has measurements
    per_entry = {"match a made framework": len(M_), "building blocks known": c.refcode.nunique(), c1_label: c1.refcode.nunique(),
                 "linker replaced, fully or in part": len(c), "comparable simulated CO$_2$": int(comparable.sum()),
                 "clearly higher uptake (≥1.5×)": len(c3_first), "pores open to CO$_2$": len(c3), "not in the CSD": len(notcsd_all),
                 f"among the {a.window} nearest": len(near_all)}                 # (record, structure) pairs, for the numbers file

    ue = E[E.refcode.isin(EX["refcodes"])].sort_values("nist_isotherms", ascending=False).iloc[0]
    wl = f"water-stable (WS24 label {int(ue.water_label)})" if pd.notna(ue.water_label) else "no stability label in WS24 or MOFSimplify"
    txt_anchor = (f"{EX['name']}, made ({ue.refcode}): {wl}; {int(ue.nist_isotherms)} CO2 isotherms "
                  f"({int(ue.nist_papers)} papers), median {ue.nist_q015_median:.2f} mmol/g at 0.15 bar")
    nist = pd.read_csv(a.nist); nist = nist[nist.temperature_K.between(290, 310)]
    Mr = measured_ratios(nist)
    openp = c.pores_open.map(lambda v: v is True or v == "True") if "pores_open" in c.columns else pd.Series(True, index=c.index)
    D = c[c.kind.isin(DECORATED) & comparable & openp].copy()          # (c) uses the open-pore test too
    D["ratio"] = D.co2_candidate / D.co2_anchor

    G = c[c.refcode == EX["variant_refcode"]]                   # every C2 variant of the example framework
    NN = pd.read_csv(RC / "nearest_k.csv") if (RC / "nearest_k.csv").exists() else None   # its k nearest, any chemistry
    NN = NN[NN.refcode == EX["variant_refcode"]] if NN is not None else None
    T, use_dist, cut = near_table(G, NN, EX["refcodes"])
    if cut is None:                                               # window as a position, until distances exist
        cut = float(a.window)
    anc_co2 = (float(NN.anchor_co2_uptake.dropna().iloc[0]) if NN is not None and len(NN) and "anchor_co2_uptake" in NN.columns
               and NN.anchor_co2_uptake.notna().any() else float(G.co2_anchor.dropna().iloc[0]))   # uptake of the main record
    # ---- the two structures of (b): best simulated uptake within the window, and the Pareto pick
    pool = T[T.unmade & T.open & (T.cls != "same")]
    PF = pareto(pool) if len(pool) else pool                      # front of every unmade open-pore structure (drawn in d)
    poolv = pool[pool["from"] == "variant"]                        # the framework's own linker variants
    PFv = pareto(poolv) if (a.pareto_pool == "variants" and len(poolv)) else PF   # front the Pareto pick is taken from
    poold = T[T.open & (T.cls != "same") & (T["from"] == "variant")]            # drawn on --front show: the framework's open-pore
    PFd = pareto(poold) if len(poold) else poold                                 # variants, made or not
    c3v = poolv[(poolv.ratio >= 1.5) & (poolv.co2 - poolv.co2 / poolv.ratio >= 0.5)]   # own variants passing C3 (unmade, open)
    own_max = float(T[T.cls == "same"].co2.max()) if (T.cls == "same").any() else float(anc_co2)   # highest record of the framework
    own_max = max(own_max, float(anc_co2))
    c3v = c3v[c3v.co2 > own_max]                                   # and above every record of the framework itself
    rule = a.pick2
    win_lab = f"best within {a.window} nearest"
    if a.pick:
        S1, S2 = (T[T.entry == e].iloc[0] for e in a.pick)
        s2_rule, rule, win_lab = "given", "nearest-c3", "clearly higher, already made"   # keep the titles
    else:
        win = pool[pool.x <= cut]
        S1 = win.sort_values("co2").iloc[-1] if len(win) else pool.sort_values("x").iloc[0]
        Tv = T[T["from"] == "variant"]
        madev = Tv[~Tv.unmade & Tv.open & (Tv.ratio >= 1.5) & (Tv.co2 - Tv.co2 / Tv.ratio >= 0.5) & (Tv.co2 > own_max)]
        if a.pick1 == "made-c3" and len(madev):                 # nearest clearly higher own variant that the CSD already holds
            S1 = madev.sort_values("x").iloc[0]
            win_lab = "clearly higher, already made"
        elif a.pick1 == "made-c3":
            print("no made own variant passes C3: first pick falls back to the best within the window")
        c3v = c3v[c3v.entry != S1.entry]                      # the second slot never repeats the first pick
        if rule == "nearest-c3" and len(c3v):
            S2 = c3v.sort_values("x").iloc[0]
            s2_rule = (f"nearest own variant that is clearly higher (>= 1.5x and +0.5 mmol/g over its reference record and above "
                       f"every record of the framework, {own_max:.2f} mmol/g), pores open, not in the CSD")
        elif rule == "highest" and len(poolv):
            S2 = poolv.sort_values("co2").iloc[-1]
            s2_rule = "highest simulated uptake among the own unmade open-pore variants"
        else:
            rule = "knee"
            S2 = knee(PFv) if len(PFv) else S1
            if S2.entry == S1.entry and len(PFv) > 1:            # same structure: take the front's highest uptake instead
                S2 = PFv.sort_values("co2").iloc[-1]
            front = "front of the framework's own variants" if PFv is not PF else "front"
            s2_rule = f"knee of the {front}" if S2.entry == knee(PFv).entry else f"highest uptake on the {front} (the knee is the first pick)"
    pick2_title = {"nearest-c3": "nearest clearly higher variant", "knee": "Pareto pick", "highest": "highest own variant",
                   "given": "second pick"}[rule]
    pick2_short = {"nearest-c3": "nearest clearly higher"}.get(rule, pick2_title)   # (b) label: the third label must stay short
    win_short = win_lab                                            # (b) labels: the long made/unmade titles take two lines
    if win_lab == "clearly higher, already made" and rule == "nearest-c3":
        pick2_title = "clearly higher, not in the CSD"
        win_short, pick2_short = "clearly higher,\nalready made", "clearly higher,\nnot in the CSD"
    d1, d2 = describe(S1, EX["name"]), describe(S2, EX["name"])
    import json
    (a.out / "selected.json").write_text(json.dumps([d1, d2], indent=1), encoding="utf-8")   # linkers.py draws the linkers
    co2 = [anc_co2, float(S1.co2), float(S2.co2)]
    ranks = [float(S1.rank_block), float(S2.rank_block)]          # (b) shows positions even when (d) uses distances
    txt_cand = (f"{S1.entry} ({win_lab}): simulated CO2 {co2[1]:.2f} vs {co2[0]:.2f} mmol/g; position {S1.rank_block:.0f}; "
                f"largest free sphere {S1.df:.1f} A; kind {S1.cls}; {d1['label']}")
    txt_cand2 = (f"{S2.entry} ({pick2_title}, {s2_rule}): simulated CO2 {co2[2]:.2f} vs {co2[0]:.2f} mmol/g; "
                 f"position {S2.rank_block:.0f}; largest free sphere {S2.df:.1f} A; kind {S2.cls}; {d2['label']}")

    pores = None                                                   # pore discs on the framework picture
    if not a.no_pores and EX.get("cell") and a.mof_picture.exists():
        cell = EX["cell"]
        cif = STACK / EX["cif"] if EX.get("cif") else None
        if cif and cif.exists():                                   # cell from the CSD CIF when it is on this machine
            t = cif.read_text(errors="ignore")
            cell = tuple(float(re.search(rf"_cell_length_{x}\s+([\d.]+)", t).group(1)) for x in "abc")
        centres, per_a = pore_channels(plt.imread(a.mof_picture), cell)
        lcd = a.lcd if a.lcd else pore_lcd(EX["refcodes"][0], R, a.core_csv)
        if centres and per_a and lcd:
            pores = (centres, per_a, lcd)
            print(f"pores: {len(centres)} discs of diameter {lcd:.1f} A (largest cavity diameter) on the {EX['name']} picture")
    pic1 = [Path(p) for p in d1["pictures"]] if d1.get("pictures") else Path(d1["picture"])
    pic2 = [Path(p) for p in d2["pictures"]] if d2.get("pictures") else Path(d2["picture"])
    # the nearer pick is labelled from the top-left corner, the farther one from the top-right, so the two leader
    # lines never cross (pick 2 at position 20 sat left of pick 1 at 61 and the lines crossed)
    TL, TR = (0.03, 0.76, "left"), (0.97, 0.93, "right")
    corners = ([(S1.entry, win_lab, TL), (S2.entry, pick2_title, TR)] if float(S1.rank_block) <= float(S2.rank_block)
               else [(S1.entry, win_lab, TR), (S2.entry, pick2_title, TL)])
    front_kw = dict(front=PFd if a.front == "show" else (PFv if rule == "knee" else PFv.iloc[:0]),   # --front show: made or not
                    front_label="Pareto front" if a.front == "show" else ("Pareto front, own variants" if PFv is not PF else "Pareto front, unmade"),
                    name=EX["name"])
    if a.layout == "three":
        # ---- figure: (a) cascade above (b) the three structures on the left, (c) the map on the right; 8 pt text
        global FS
        FS = 8
        matplotlib.rcParams.update({"font.size": 8, "axes.labelsize": 8, "xtick.labelsize": 8, "ytick.labelsize": 8,
                                    "legend.fontsize": 8})
        fig = plt.figure(figsize=(style.DOUBLE, 4.6))
        ax_a = fig.add_axes([0.035, 0.565, 0.13, 0.40])            # narrower (map larger, funnel tighter)
        panel_cascade(ax_a, steps, short=STEP_SHORT, bar_h=0.86)  # thicker bars around the same text
        # (b) labels: whether made, no linker names (the caption names them; --b-names puts them back)
        lab1 = f"{win_short}\n{d1['label']}" if a.b_names else win_short.replace("clearly higher,\n", "")
        lab2 = f"{pick2_short}\n{d2['label']}" if a.b_names else pick2_short.replace("clearly higher,\n", "")
        panel_structures(fig, (0.0, 0.015, 0.39, 0.46), a.mof_picture, [a.mof_picture, pic1, pic2],
                         [f"{EX['name']} (made)", lab1, lab2],
                         [C_EXP, d1["colour"], d2["colour"]], co2, ranks, name=EX["name"], k=a.window, pores=pores, bars_=False,
                         parent=None if a.no_parent else HERE / "linker_BDC.png",
                         node_label=None if a.no_node else "VO$_6$ chain", node_data=node_data,
                         chain_pic=chain_pic if a.node_style == "chain" else None)
        ax_d = fig.add_axes([0.475, 0.10, 0.51, 0.75])
        panel_near(ax_d, T, anc_co2, cut, use_dist, marked=corners, short=True, ylo_min=Y_FLOOR, clean=True, **front_kw)
        fig.text(0.0, 0.985, "a", fontsize=9, weight="bold", va="top")
        fig.text(0.0, 0.475, "b", fontsize=9, weight="bold", va="top")
        fig.text(0.405, 0.985, "c", fontsize=9, weight="bold", va="top")
        style.save(fig, a.out, a.name)
        # ESI figure: the added groups (panel c of the four-panel layout), single column
        fs = plt.figure(figsize=(style.SINGLE, 3.9))
        ax_s = fs.add_axes([0.30, 0.10, 0.67, 0.66])
        rows = panel_groups(ax_s, D, Mr, EX["refcodes"], name=EX["name"], marks=a.marks)
        ax_s.get_legend().set_bbox_to_anchor((-0.42, 1.0))           # legend from the left edge of the figure: room for two columns
        a.si_out.mkdir(parents=True, exist_ok=True)
        style.save(fs, a.si_out, a.si_name)
        Gn = T[T["from"] == "variant"]
    else:
        # ---- figure (four panels, the earlier layout): (a) funnel | (b) structures on top; (c) groups | (d) map below
        fig = plt.figure(figsize=(style.DOUBLE, 5.4))
        if a.funnel == "cascade":                                      # bars on a log axis, labels to the right, nothing else
            ax_a = fig.add_axes([0.045, 0.565, 0.15, 0.40])
            panel_cascade(ax_a, steps)
        else:
            ax_a = fig.add_axes([0.02, 0.545, 0.41, 0.41])
            panel_funnel(ax_a, steps)
        box_b = (0.455, 0.545, 0.535, 0.44)
        panel_structures(fig, box_b, a.mof_picture, [a.mof_picture, pic1, pic2],
                         [f"{EX['name']} (made)", f"{win_short}\n{d1['label']}", f"{pick2_short}\n{d2['label']}"],
                         [C_EXP, d1["colour"], d2["colour"]], co2, ranks, name=EX["name"], k=a.window, pores=pores)
        ax_c = fig.add_axes([0.115, 0.07, 0.36, 0.355 if a.marks == "series" else 0.38])   # four legend rows need top 0.425
        rows = panel_groups(ax_c, D, Mr, EX["refcodes"], name=EX["name"], marks=a.marks)
        ax_d = fig.add_axes([0.60, 0.09, 0.385, 0.335])             # top at 0.425: the four legend rows stay clear of (b)
        panel_near(ax_d, T, anc_co2, cut, use_dist, marked=corners, **front_kw)
        Gn = T[T["from"] == "variant"]
        label(fig, ax_a, "a", dx=0.0, top=0.985); fig.text(0.43, 0.985, "b", fontsize=9, weight="bold", va="top")
        label(fig, ax_c, "c", dx=0.105, top=0.525); label(fig, ax_d, "d", dx=0.065, top=0.525)
        style.save(fig, a.out, a.name)

    # ---- numbers file
    nr = lambda df: int((df.route == "DB1 name").sum()) if "route" in df.columns else 0   # chemistry read from DB1 entry names
    by_name = {"linker replaced, fully or in part": nr(c), "comparable simulated CO$_2$": nr(c[comparable]),
               "clearly higher uptake (≥1.5×)": nr(c3u if c3u is not None else c3), "pores open to CO$_2$": nr(c3),
               "not in the CSD": nr(notcsd_all), f"among the {a.window} nearest": nr(near_all)}   # keyed by the funnel label
    L = ["# Use-case figure numbers", "", f"Inputs: {RH}, {a.nist}", "", "## (a) funnel", "",
         f"Matched made frameworks: {M_.refcode.nunique()} CSD entries = {n_fw(M_.refcode)} frameworks (caption); clearly higher = >= 1.5x and "
         f"+0.5 mmol/g over the reference record. The figure counts {a.count}; a structure passes a step when it passes from at least "
         f"one record of its framework. Entries = (CSD record, structure) pairs. Records joined into one framework (same matched "
         f"structure, or same metal and own linker): " + "; ".join(" + ".join(sorted(g)) for g in
         pd.Series(list(fid.keys())).groupby(pd.Series(list(fid.values()))).apply(list) if len(g) > 1) + ".", "",
         "| step | in the figure | entries | of which chemistry from DB1 entry names (no MOFid) |", "|---|---:|---:|---:|"]
    key = lambda t: t.split(" (")[0] if t.startswith("not in the CSD") else t
    L += [f"| {t} | {n:,} | {per_entry.get(key(t), '') if per_entry.get(key(t), '') == '' else format(per_entry[key(t)], ',')} | "
          f"{format(by_name[key(t)], ',') if key(t) in by_name else ''} |"
          for h, n, t, _ in steps if n is not None]
    ev = lambda r: " + ".join([*(["stability"] if (str(r.water_label) not in ("", "nan") or str(r.measured_Td_C) not in ("", "nan")) else []),
                               *(["CO2"] if float(r.nist_isotherms) > 0 else [])]) or "none"
    L += ["", f"C1 rule: {c1_rule}; anchors passing C1: {len(c1_all)} of {len(E)}, of which {len(c1)} among the "
          f"{c.refcode.nunique()} with known building blocks (the funnel step): " +
          ", ".join(f"{r.refcode} ({ev(r)}{'' if r.refcode in set(c.refcode) else ', no building blocks'})" for r in c1_all.sort_values('refcode').itertuples())]
    if len(near_all):
        L += ["", f"Candidates passing C3, not in the CSD and among the {a.window} nearest under all three weightings "
              f"({len(near_all)} entries, {near_all.entry.nunique()} structures; C1 of the anchor shown):", ""]
        L += [f"- {r.entry} ({r.refcode}, C1 {'yes' if r.C1 else 'no'}): {r.replaced} -> {r.by} ({r.replacement}); CO2 "
              f"{r.co2_candidate:.2f} vs {r.co2_anchor:.2f} ({r.ref_record}); ranks {r.rank_block:.0f} / {r.rank_plain:.0f} / "
              f"{r.rank_rank:.0f}; Df {float(r.df_candidate):.2f} A; CSD hits {float(r.csd_hits):.0f}" for r in near_all.itertuples()]
    elif len(notcsd_all):
        w = notcsd_all.assign(worst=notcsd_all[["rank_block", "rank_plain", "rank_rank"]].max(axis=1)).sort_values("worst")
        L += ["", "Nearest of the 'not found in the CSD' candidates (worst rank over the three weightings):", ""]
        L += [f"- {r.entry} ({r.refcode}): ranks {r.rank_block:.0f} / {r.rank_plain:.0f} / {r.rank_rank:.0f}, CO2 "
              f"{r.co2_candidate:.2f} vs {r.co2_anchor:.2f}" for r in w.head(5).itertuples()]
    notes = [f"- {e}: {OTHER_NOTE[e]}" for e in (S1.entry, S2.entry) if e in OTHER_NOTE]
    L += ["", f"## (b) example: {EX['name']}", "", txt_anchor, "", txt_cand, txt_cand2, *notes, "",
          f"- window = the {a.window} nearest ARC-MOF structures (cut-off {cut:,.3g}{' in distance' if use_dist else ''}); "
          f"pool for the picks = unmade, open pores, not {EX['name']} itself: {len(pool)} structures ({(pool['from'] == 'variant').sum()} linker variants, "
          f"{(pool['from'] == 'nearest').sum()} of other chemistry among the nearest); unsearched CSD counts as unmade",
          f"- pictures: {d1['picture']} and {d2['picture']} (linkers.py draws linker pictures from selected.json; a structure of other "
          f"chemistry needs structures/arc_cif.py + render_mof.py)"]
    L += ["",
          "## (c) simulated ratio per group (decorated candidates with comparable simulated CO2)", "",
          f"{len(D)} candidates around {D.refcode.nunique()} anchors (comparable simulated CO2, pores open to CO2); "
          f"{nr(D)} of them with chemistry from DB1 entry names (no MOFid).", "", "| group | n | from DB1 names | anchors | median | 10th | 90th |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        v = D.ratio[D.type == r]
        L.append(f"| {r} | {len(v)} | {nr(D[D.type == r])} | {D.refcode[D.type == r].nunique()} | {v.median():.2f} | {v.quantile(.1):.2f} | {v.quantile(.9):.2f} |")
    L += ["", "Measured (NIST, 290-310 K, median q at 0.15 bar, matched by material name):", "",
          "| framework | group | ratio | isotherms (papers) | parent isotherms | q, parent q (mmol/g) | material |", "|---|---|---:|---|---:|---|---|"]
    L += [f"| {m.framework} | {m.group} | {m.ratio:.2f} | {m.isotherms} ({m.papers}) | {m.parent_isotherms} | {m.q:.2f}, {m.parent_q:.2f} | {m.names} |"
          for m in Mr.itertuples()]
    L += ["", "Per anchor (decorated candidates with comparable simulated CO2):", "", "| anchor | n | median ratio | 10th | 90th |",
          "|---|---:|---:|---:|---:|"]
    for rc, g in D.groupby("refcode"):
        L.append(f"| {rc} | {len(g)} | {g.ratio.median():.2f} | {g.ratio.quantile(.1):.2f} | {g.ratio.quantile(.9):.2f} |")
    for lab_, rcs in (("MIL-47(V) (WIDQEG + JUMCOL)", ["WIDQEG", "JUMCOL"]),):
        g = D[D.refcode.isin(rcs)]
        if len(g):
            L.append(f"| {lab_} | {len(g)} | {g.ratio.median():.2f} | {g.ratio.quantile(.1):.2f} | {g.ratio.quantile(.9):.2f} |")
    W = c.assign(worst=c[["rank_block", "rank_plain", "rank_rank"]].max(axis=1),
                 grp=np.where(c.kind == "different backbone", "different backbone",
                              np.where(c.kind.isin(["substituents on same linker", "ring fused onto same linker"]), "decorated",
                                       np.where(c.kind.astype(str).str.startswith("mixed"), "mixed linkers", "other"))))
    L += ["", "## Kind of linker change: all C2 candidates and those passing C3", "",
          "| set | kind | n | placed in ARC-MOF space | median block rank | block rank <= 1,000 | block rank <= 50 | "
          "median worst rank (3 weightings) | worst rank <= 1,000 | largest ratio |",
          "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for set_, X in (("all C2", W), ("C3", W[W.C3 == True])):
        for kd, g in X.groupby("grp"):
            r = g.co2_candidate / g.co2_anchor
            L.append(f"| {set_} | {kd} | {len(g):,} | {g.worst.notna().sum():,} | {g.rank_block.median():,.0f} | "
                     f"{(g.rank_block <= 1000).sum():,} | {(g.rank_block <= 50).sum():,} | {g.worst.median():,.0f} | "
                     f"{(g.worst <= 1000).sum():,} | {r.max():.2f} |")
    hits = pd.to_numeric(dec.csd_hits, errors="coerce")
    mixed3 = c3[c3.by.astype(str).str.contains("; ")]; hm = pd.to_numeric(mixed3.csd_hits, errors="coerce")
    L += ["", "## CSD check of the C3 candidates", "",
          f"- all C3 candidates: {len(c3)}; searched {c3hits.notna().sum()}; with CSD hits {(c3hits > 0).sum()}; "
          f"with none {(c3hits == 0).sum()}; not searched {unsearched}",
          f"- of which decorated (one new linker): {len(dec)}; searched {hits.notna().sum()}; with CSD hits {(hits > 0).sum()}; "
          f"with none {(hits == 0).sum()}; not searched {hits.isna().sum()}",
          f"- of which mixed linkers (two or more new linkers, one search per candidate that must hold the metal and every linker): "
          f"{len(mixed3)}; with CSD hits {(hm > 0).sum()}; with none {(hm == 0).sum()}; not searched {hm.isna().sum()}"]
    u8 = c[c.entry.str.startswith("DB1-Uio66Zr-irmof8", na=False)]
    if len(u8):
        h8 = pd.to_numeric(u8.csd_hits, errors="coerce")
        L.append(f"- UiO-66 with 2,6-NDC (DB1 irmof8, DUT-52 type): {len(u8)} ARC-MOF entries; CSD hits "
                 f"{', '.join(sorted({f'{v:.0f}' for v in h8.dropna()})) or 'not searched'}")
    V = T[T["from"] == "variant"]; O = T[T["from"] == "nearest"]
    L += ["", f"## (d) structures near {EX['name']} ({EX['variant_refcode']}), no projection", "",
          f"- x = {'distance in the block-weighted descriptor space' if use_dist else 'position among all ARC-MOF structures sorted by block-weighted distance'}; window {cut:,.3g}",
          f"- y = simulated CO2 uptake (mmol/g); lines at the main record ({anc_co2:.2f}) and 1.5x ({1.5 * anc_co2:.2f}); Pareto front and knee on uptake",
          f"- linker variants plotted: {len(V):,} (decorated {(V.cls == 'decorated').sum():,}, different linker(s) {(V.cls == 'backbone').sum():,}, "
          f"other {(V.cls == 'other').sum():,}; part of the linker replaced {int(V.part.sum()):,}); within the window {(V.x <= cut).sum():,}; "
          f"ratio >= 1.5 with open pores {((V.ratio >= 1.5) & V.open).sum():,}",
          f"- other structures among the nearest (nearest_k.csv): {len(O):,} (different chemistry: made {(O.cls == 'made').sum():,}, hypothetical {(O.cls == 'other').sum():,}; "
          f"other records of {EX['name']} {(O.cls == 'same').sum():,})",
          f"- median x: decorated {V.x[V.cls == 'decorated'].median():,.3g}, different linker(s) {V.x[V.cls == 'backbone'].median():,.3g}; "
          f"median ratio: decorated {V.ratio[V.cls == 'decorated'].median():.2f}, different linker(s) {V.ratio[V.cls == 'backbone'].median():.2f}",
          "", f"- Pareto front of the unmade, open-pore structures (nothing both closer and higher): {len(PF)} points"]
    L += [f"  - {r.entry}: x {r.x:,.3g}, {r.co2:.2f} mmol/g, {r.ratio:.2f}x, Df {r.df:.1f} A, {r.cls}{', part' if r.part else ''}" for r in PF.itertuples()]
    L += ["", f"- Pareto front drawn with --front show (the framework's open-pore linker variants, made or not): {len(PFd)} points"]
    L += [f"  - {r.entry}: x {r.x:,.3g}, {r.co2:.2f} mmol/g, {r.ratio:.2f}x, Df {r.df:.1f} A, {r.cls}{', part' if r.part else ''}, {'unmade' if r.unmade else 'in the CSD'}" for r in PFd.itertuples()]
    if PFv is not PF:
        L += ["", f"- Pareto front of the framework's own unmade, open-pore linker variants (the Pareto pick is its knee): {len(PFv)} points"]
        L += [f"  - {r.entry}: x {r.x:,.3g}, {r.co2:.2f} mmol/g, {r.ratio:.2f}x, Df {r.df:.1f} A, {r.cls}{', part' if r.part else ''}" for r in PFv.itertuples()]
    if len(O):
        L += ["", "  other structures among the nearest:", ""] + [f"  - {r.entry}: x {r.x:,.3g}, {r.co2:.2f} mmol/g, {r.ratio:.2f}x, Df {r.df:.1f} A, {r.cls}"
                                                                  for r in O.sort_values("x").itertuples()]
    AR = pd.read_csv(RC / "anchor_records.csv") if (RC / "anchor_records.csv").exists() else None
    if AR is not None and len(AR):
        AR = AR[AR.refcode.isin(EX["refcodes"])]
        L += ["", f"- records of {EX['name']} in ARC-MOF (reference of each variant = the record of its own generator, else the "
              f"experimental record; variants keep their ratio to that record; main record = first anchor position, neighbours counted from it):"]
        L += [f"  - {r.refcode}: {r.record} ({r.generator}), position {r.rank_from_main:,.0f} from {r.main_record}, distance {r.dist_block:.3g}"
              for r in AR.sort_values("rank_from_main").itertuples()]
        S = T[T.cls == "same"]
        if len(S):
            L.append(f"  - plotted in (d) as red triangles, band to x = {S.x.max():,.3g}; uptake {S.co2.min():.2f}-{S.co2.max():.2f} mmol/g, ratio to the main record {S.ratio.min():.2f}-{S.ratio.max():.2f}")
    if N_BELOW is not None:
        L += ["", f"panel c: {N_BELOW} structures with a simulated uptake below {Y_FLOOR:g} mmol/g are not shown "
                  f"({N_CLOSED} of them with a largest free sphere below 3.3 Å)"]
    (a.out / f"{a.name}_numbers.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
