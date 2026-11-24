"""SI Figure 1: the ontology of the joined database. One ontology in two panels by topic: (a) frameworks, records,
structures and values; (b) units, provenance, building units and synthesis (classes of the extension, merged into the
same ontology). Attributes are summarised in the boxes.

A drawing, not a data plot. Every class and link comes from the ontology and its mapping to the database
(knowledge_graph/ontology/). It needs no input files.

How to read it
  - One box per class: name in bold, then what it is and its main attributes.
  - Arrows are links (object properties), read from tail to head: "SourceRecord recordOf Framework".
  - The grey frame is SourceAssertion (a kind of FrameworkAssertion): its five classes are each about a
    Framework and reported by a SourceRecord, so those two links are drawn once, from the frame.
  - Not drawn: fragmentOfRepresentation (ChemicalAssertion to StructuralRepresentation), which repeats the
    path through Decomposition.

Run (any machine with matplotlib; make the final files where Arial is installed):
    cd paper
    ~/.venvs/mof/bin/python figures/si_fig1/si_fig1.py
Writes si_fig1.pdf / .tiff / .png next to this script.
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle

HERE = Path(__file__).resolve().parent
import argparse  # noqa: E402
_ap = argparse.ArgumentParser()
_ap.add_argument("--out", type=Path, default=HERE, help="output folder (default: next to this script)")
OUT = _ap.parse_args().out
for p in (HERE.parent,):  # figures/style.py
    if (p / "style.py").exists():
        sys.path.insert(0, str(p))
        break
import style  # noqa: E402

DARK = "#2D2D2D"
FILL, FILL_HUB, BAND = "#FFFFFF", "#F6DCA6", "#EFEFEF"  # hub colour as the measured sources in fig_sources
EDGE = "#4D4D4D"
LW = 0.7
FS_NAME, FS_TEXT = 7.5, 7  # RSC: nothing under 7 pt
LINE = 0.31  # line spacing in cm at 7 pt

HA, HB = 13.35, 9.2   # cm: panel a (curated-1, as before) on top, panel b (the extensions) below
W, H = style.DOUBLE_CM, HA + HB  # drawn at final size, 1 data unit = 1 cm
fig = plt.figure(figsize=(W / 2.54, H / 2.54))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.set_aspect("equal")
ax.axis("off")


def box(x, y, w, h, name, lines=(), fill=FILL):
    """Rounded box with the class name in bold and up to three short lines."""
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.1",
                                fc=fill, ec=EDGE, lw=LW, zorder=2))
    top = y + h - 0.12
    ax.text(x + 0.13, top, name, fontsize=FS_NAME, weight="bold", color=DARK, va="top", ha="left", zorder=3)
    for i, s in enumerate(lines):
        ax.text(x + 0.13, top - 0.36 - i * LINE, s, fontsize=FS_TEXT, color=DARK, va="top", ha="left", zorder=3)
    return dict(x=x, y=y, w=w, h=h, l=x, r=x + w, b=y, t=y + h, cx=x + w / 2, cy=y + h / 2)


def link(points, label=None, at=None, ha="center", va="bottom", rot=0):
    """Polyline through points with an arrow head on the last segment, and the link name at `at`."""
    if len(points) > 2:
        xs, ys = zip(*points[:-1])
        ax.plot(xs, ys, color=EDGE, lw=LW, solid_capstyle="butt", zorder=1)
    ax.add_patch(FancyArrowPatch(points[-2], points[-1], arrowstyle="-|>,head_length=2.6,head_width=1.5",
                                 color=EDGE, lw=LW, shrinkA=0, shrinkB=0, zorder=1))
    if label:
        ax.text(*at, label, fontsize=FS_TEXT, style="italic", color=DARK, ha=ha, va=va, rotation=rot, zorder=3)


# ---------------------------------------------------------------- columns (cm)
XA, WA = 0.3, 3.7      # structures
XB, WB = 6.25, 4.7      # framework and what the sources say
XC, WC = 13.6, 3.3     # curves and synthesis (top), what qualifies a value (bottom); moved right so "associatedFramework" fits
YT = H - 0.6 - 0.45    # top of the boxes
H1, H2, H3 = 0.85, 1.15, 1.45  # box heights for one, two and three lines

YH = H - 0.15 - 0.45
ax.text(0, H - 0.05, "a", fontsize=9, weight="bold", color=DARK, va="top")
ax.text(0.3, H - 0.1, "Frameworks, records, structures and values", fontsize=FS_NAME, weight="bold", color=DARK, va="top")
ax.text(XA, YH, "Structures", fontsize=FS_TEXT, weight="bold", color=DARK, va="top")
ax.text(XB, YH, "The framework and what the sources say", fontsize=FS_TEXT, weight="bold", color=DARK, va="top")
ax.text(XC, YH, "Curves and synthesis", fontsize=FS_TEXT, weight="bold", color=DARK, va="top")

# ---------------------------------------------------------------- middle column
mat = box(XB, YT - 2.15, WB, 2.15, "Framework",
          ["one framework, one numeric ID",
           "joined by full refcode, equal",
           "coordinates or bonded network",
           "flag: experimental, hypothetical"], FILL_HUB)
rec = box(XB, mat["b"] - 0.75 - H2, 3.3, H2, "SourceRecord",
          ["one entry in one database", "with its own ID there"])

FT = rec["b"] - 0.75   # frame top
FX, FW = XB - 0.2, WB + 0.4
G = 0.22
ys = FT - 0.5
obs = box(XB, ys - H3, WB, H3, "Observation",
          ["a number: property, value, unit,", "method; gas uptake adds gas, T,", "pressures, mixture, scenario"])
geo = box(XB, obs["b"] - G - H2, WB, H2, "GeometryProfile", ["PLD, LFPD, LCD, surface area,", "pore volume, void fraction"])
top = box(XB, geo["b"] - G - H1, WB, H1, "TopologyAssignment", ["net name as reported, with its method"])
chem = box(XB, top["b"] - G - H1, WB, H1, "ChemicalAssertion", ["refcode, node or linker SMILES"])
cry = box(XB, chem["b"] - G - H1, WB, H1, "CrystalMetadata", ["space group and other crystal facts"])
FB = cry["b"] - 0.2    # frame bottom
ax.add_patch(Rectangle((FX, FB), FW, FT - FB, fc=BAND, ec="none", zorder=0))
ax.text(FX + 0.13, FT - 0.1, "SourceAssertion (a FrameworkAssertion)", fontsize=FS_TEXT, weight="bold",
        color=DARK, va="top", ha="left")

xr = rec["l"] + 1.6
link([(xr, rec["t"]), (xr, mat["b"])], "recordOf", (xr + 0.12, (rec["t"] + mat["b"]) / 2), ha="left", va="center")
link([(xr, FT), (xr, rec["b"])], "reportedBy", (xr + 0.12, (FT + rec["b"]) / 2), ha="left", va="center")
xa = XB + WB - 0.4
link([(xa, FT), (xa, mat["b"])], "aboutFramework", (xa + 0.1, (FT + mat["b"]) / 2), ha="left", va="center")

# ---------------------------------------------------------------- left column
srel = box(XA, YT - H2, WA, H2, "StructureRelationship", ["typed link between two", "coordinate sets"])
srep = box(XA, srel["b"] - 0.6 - H2, WA, H2, "StructuralRepresentation",
           ["coordinates in a file, outside", "the graph; checksum, sites"])
prov = box(XA, srep["b"] - 0.6 - H2, WA, H2, "RepresentationProvenance",
           ["is the framework experimental?", "coordinates optimised or not?"])
dec = box(XA, chem["cy"] - H3 / 2, 3.1, H3, "Decomposition",
          ["one cut into nodes and", "linkers, from the source", "or a MOFid run"])

link([(srel["cx"], srel["b"]), (srel["cx"], srep["t"])], "linksFrom, linksTo",
     (srel["cx"] + 0.12, (srel["b"] + srep["t"]) / 2), ha="left", va="center")
xp = prov["l"] + 0.5
link([(xp, prov["t"]), (xp, srep["b"])], "describesRepresentation", (xp + 0.12, (prov["t"] + srep["b"]) / 2),
     ha="left", va="center")
y_ro = mat["b"] + 0.2
link([(srep["r"], y_ro), (mat["l"], y_ro)], "representationOf", ((srep["r"] + mat["l"]) / 2, y_ro + 0.04))
# Decomposition up to the representation it cut, and Observation to the representation it was computed on
x1, x2 = srep["r"] + 0.45, srep["r"] + 1.3
y1, y2 = srep["b"] + 0.2, srep["b"] + 0.5
link([(dec["r"], dec["cy"] + 0.3), (x1, dec["cy"] + 0.3), (x1, y1), (srep["r"], y1)], "usesRepresentation",
     (x1 - 0.08, (dec["cy"] + y1) / 2), ha="right", va="center", rot=90)
link([(obs["l"], obs["cy"]), (x2, obs["cy"]), (x2, y2), (srep["r"], y2)], "associatedRepresentation",
     (x2 + 0.08, (obs["cy"] + y2) / 2), ha="left", va="center", rot=90)
link([(chem["l"], dec["cy"] - 0.25), (dec["r"], dec["cy"] - 0.25)], "partOfDecomposition",
     ((chem["l"] + dec["r"]) / 2, dec["cy"] - 0.25 - 0.06), va="top")

# ---------------------------------------------------------------- right column, top: curves and synthesis
GAP = 0.42
syn = box(XC, YT - H1, WC, H1, "SynthesisProcedure", ["T, time, yield, solvents"])
evi = box(XC, syn["b"] - GAP - H1, WC, H1, "AssociationEvidence", ["why linked, and how firmly"])
iso = box(XC, evi["b"] - GAP - H1, WC, H1, "Isotherm", ["adsorption curve: gas, T"])
pt = box(XC, iso["b"] - GAP - H1, WC, H1, "AdsorptionPoint", ["pressure, uptake, species"])
for b, prop in ((syn, "associatedFramework"), (evi, "aboutFramework")):
    link([(b["l"], b["cy"]), (mat["r"], b["cy"])], prop, ((b["l"] + mat["r"]) / 2, b["cy"] + 0.04))
xi, yi = iso["l"] - 0.12, mat["b"] + 0.25   # the isotherm sits lower than the framework box: bend next to it,
link([(iso["l"], iso["cy"]), (xi, iso["cy"]), (xi, yi), (mat["r"], yi)], "associatedFramework",  # label under the line
     ((mat["r"] + xi) / 2, yi - 0.05), va="top")
xe = XC + 0.9
link([(xe, evi["t"]), (xe, syn["b"])], "linkedProcedure", (xe + 0.1, (evi["t"] + syn["b"]) / 2), ha="left", va="center")
link([(xe, evi["b"]), (xe, iso["t"])], "linkedCurve", (xe + 0.1, (evi["b"] + iso["t"]) / 2), ha="left", va="center")
link([(xe, pt["t"]), (xe, iso["b"])], "pointOf", (xe + 0.1, (pt["t"] + iso["b"]) / 2), ha="left", va="center")

# ---------------------------------------------------------------- right column, bottom: what qualifies a value
ax.text(XC, pt["b"] - 0.4, "What qualifies a value", fontsize=FS_TEXT, weight="bold", color=DARK, va="top")
qtop = pt["b"] - 0.8
quals = [("PropertyKind", "definition, unit, status", "ofProperty"),
         ("Unit", "symbol as stored", "unit"),
         ("Method", "label within one source", "usedMethod"),
         ("SourceRelease", "version; may it be shared?", "fromRelease")]
qgap = (qtop - FB - len(quals) * H1) / (len(quals) - 1)
xt = obs["r"] + 0.55
cys = []
for i, (name, line, prop) in enumerate(quals):
    b = box(XC, qtop - H1 - i * (H1 + qgap), WC, H1, name, [line])
    cys.append(b["cy"])
    link([(xt, b["cy"]), (XC, b["cy"])], prop, (xt + 0.1, b["cy"] + 0.04), ha="left")
ax.plot([obs["r"], xt], [obs["cy"], obs["cy"]], color=EDGE, lw=LW, zorder=1)
ax.plot([xt, xt], [max(obs["cy"], cys[0]), min(obs["cy"], cys[-1])], color=EDGE, lw=LW, zorder=1)

# ---------------------------------------------------------------- key
ky = FB - 0.35
link([(XA, ky), (XA + 0.9, ky)])
ax.text(XA + 1.05, ky, "link, read from tail to head (SourceRecord recordOf Framework)", fontsize=FS_TEXT,
        color=DARK, va="center")
ax.add_patch(Rectangle((XB + 3.2, ky - 0.15), 0.5, 0.3, fc=BAND, ec="none"))
ax.text(XB + 3.82, ky, "these classes share the links of SourceAssertion", fontsize=FS_TEXT, color=DARK, va="center")

# ================================================================ panel b: the extensions
YB = HB                   # top of panel b
ax.text(0, YB - 0.05, "b", fontsize=9, weight="bold", color=DARK, va="top")
ax.text(0.3, YB - 0.1, "Units, provenance, building units and synthesis", fontsize=FS_NAME, weight="bold", color=DARK, va="top")
GB = 0.55                 # vertical gap between rows
R1 = YB - 1.0             # top of the first row


def ext(x, y, w, h, name, lines=()):
    """A class from another ontology: dashed edge, no fill."""
    b = box(x, y, w, h, name, lines)
    ax.patches[-1].set_linestyle((0, (3, 2)))
    return b


def isa(p0, p1):
    """'is a kind of': solid line with an open triangle head (subclass)."""
    ax.add_patch(FancyArrowPatch(p0, p1, arrowstyle="-|>,head_length=3.2,head_width=2.0", fc="white", ec=EDGE,
                                 lw=LW, shrinkA=0, shrinkB=0, zorder=1))


H0 = 0.55                 # box with its name only (classes already described in panel a)
# ---- units (OM)
CX1 = 0.3
ax.text(CX1, R1 + 0.45, "Units (OM)", fontsize=FS_TEXT, weight="bold", color=DARK, va="top")
bo = box(CX1, R1 - H1, 2.3, H1, "Observation", ["value as stored"], FILL_HUB)
bm = ext(3.0, R1 - H1, 1.9, H1, "om:Measure", ["number + unit"])
bou = ext(3.0, bm["b"] - GB - H1, 1.9, H1, "om:Unit", ["standard unit"])
bu = box(CX1, bou["b"] - GB - H0, 2.3, H0, "Unit", [], FILL_HUB)
isa((bo["r"], bo["cy"]), (bm["l"], bm["cy"]))
xo = bo["l"] + 1.2
link([(xo, bo["b"]), (xo, bou["cy"]), (bou["l"], bou["cy"])], "om:hasUnit", (xo + 0.1, bou["cy"] + 0.04), ha="left")
link([(bu["r"], bu["cy"]), (bou["cx"], bu["cy"]), (bou["cx"], bou["b"])], "omUnit", (bou["cx"] + 0.1, (bu["cy"] + bou["b"]) / 2),
     ha="left", va="center")

# ---- provenance (PROV-O)
CX2 = 5.3
ax.text(CX2, R1 + 0.45, "Provenance (PROV-O)", fontsize=FS_TEXT, weight="bold", color=DARK, va="top")
bs = box(CX2, R1 - H1, 3.9, H1, "SourceRecord, Observation", ["and the other assertions"], FILL_HUB)
bpe = ext(CX2, bs["b"] - GB - H1, 2.4, H1, "prov:Entity", ["has a provenance"])
bd = box(9.2, bs["b"] - GB - H2, 2.3, H2, "Dataset", ["one joined source", "(13, fixed facts)"])
br = box(CX2, bpe["b"] - GB - H0, 2.4, H0, "SourceRelease", [], FILL_HUB)
link([(bs["r"], bs["cy"]), (bd["cx"], bs["cy"]), (bd["cx"], bd["t"])], "fromDataset",
     (bd["cx"] + 0.1, (bs["cy"] + bd["t"]) / 2), ha="left", va="center")
isa((CX2 + 0.6, bs["b"]), (CX2 + 0.6, bpe["t"]))
isa((CX2 + 0.6, br["t"]), (CX2 + 0.6, bpe["b"]))
xr2 = 8.95
link([(br["r"], br["cy"]), (xr2, br["cy"]), (xr2, bd["cy"]), (bd["l"], bd["cy"])], "releaseOf",
     (xr2 - 0.1, br["cy"] + 0.04), ha="right", va="bottom")
# one dataset takes structures from, or uses a model trained on, another: a loop under the box
yl = bd["b"] - 0.32
ax.plot([bd["cx"] + 0.5, bd["cx"] + 0.5, bd["cx"] - 0.5], [bd["b"], yl, yl], color=EDGE, lw=LW, zorder=1)
ax.add_patch(FancyArrowPatch((bd["cx"] - 0.5, yl), (bd["cx"] - 0.5, bd["b"]), arrowstyle="-|>,head_length=2.6,head_width=1.5",
                             color=EDGE, lw=LW, shrinkA=0, shrinkB=0, zorder=1))
ax.text(bd["cx"], yl - 0.06, "takesStructuresFrom,", fontsize=FS_TEXT, style="italic", color=DARK, ha="center", va="top")
ax.text(bd["cx"], yl - 0.06 - LINE, "usesModelTrainedOn", fontsize=FS_TEXT, style="italic", color=DARK, ha="center", va="top")

# ---- building units (no subclass link to OntoMOPs: only links that help answer questions)
CX3 = 12.0
ax.text(CX3, R1 + 0.45, "Building units", fontsize=FS_TEXT, weight="bold", color=DARK, va="top")
bc = box(CX3, R1 - H0, 2.65, H0, "ChemicalAssertion", [], FILL_HUB)
bsr = box(14.8, R1 - H0, 2.1, H0, "SourceRecord", [], FILL_HUB)
bds = box(14.0, bsr["b"] - GB - H2, 2.9, H2, "DesignSpecification", ["the net and blocks", "named by a generator"])
bbu = box(12.9, bds["b"] - GB - H2, 4.0, H2, "BuildingUnit: Node or Linker", ["one unit, shared by every", "framework that contains it"])
xc = 12.6
link([(xc, bc["b"]), (xc, bbu["cy"]), (bbu["l"], bbu["cy"])], "identifiesBuildingUnit", (xc - 0.08, (bc["b"] + bbu["cy"]) / 2),
     ha="right", va="center", rot=90)
link([(bsr["cx"], bsr["b"]), (bsr["cx"], bds["t"])], "hasDesign", (bsr["cx"] - 0.1, (bsr["b"] + bds["t"]) / 2), ha="right", va="center")
link([(bds["cx"], bds["b"]), (bds["cx"], bbu["t"])], "designBuildingUnit", (bds["cx"] - 0.1, (bds["b"] + bbu["t"]) / 2),
     ha="right", va="center")


# ---- synthesis (OntoSyn): Park and SynMOF procedures as OntoSyn syntheses, with steps and inputs
R2T = bbu["b"] - 0.5      # heading of the synthesis row, under the lowest box above
R2 = R2T - 0.45           # top of its first row of boxes
ax.text(CX1, R2T, "Synthesis (OntoSyn)", fontsize=FS_TEXT, weight="bold", color=DARK, va="top")
bsp = box(CX1, R2 - H0, 3.3, H0, "SynthesisProcedure", [], FILL_HUB)
bpm = box(CX1, bsp["b"] - GB - H2, 3.3, H2, "ProductMetal", ["metal of the product:", "element, oxidation state"])
bcs = ext(4.4, R2 - H2, 3.4, H2, "syn:ChemicalSynthesis", ["yield; paper (DOI)"])
bst = ext(10.2, R2 - H2, 4.6, H2, "syn:SynthesisStep", ["HeatChill, Stir, Filter, Dry ...", "in order; T and time with OM units"])
bin_ = ext(10.2, bst["b"] - GB - H2, 4.6, H2, "syn:ChemicalInput", ["precursor or solvent: its role,", "reported name and amount"])
isa((bsp["r"], bsp["cy"]), (bcs["l"], bsp["cy"]))
xs = bsp["l"] + 1.2
link([(xs, bsp["b"]), (xs, bpm["t"])], "hasProductMetal", (xs + 0.1, (bsp["b"] + bpm["t"]) / 2), ha="left", va="center")
link([(bcs["r"], bst["cy"]), (bst["l"], bst["cy"])], "hasSynthesisStep", ((bcs["r"] + bst["l"]) / 2, bst["cy"] + 0.04))
xcs = bcs["cx"]
link([(xcs, bcs["b"]), (xcs, bin_["cy"]), (bin_["l"], bin_["cy"])], "hasChemicalInput",
     ((xcs + bin_["l"]) / 2 + 0.2, bin_["cy"] + 0.04))

# ---- key for panel b
kb = 0.25
ax.add_patch(FancyBboxPatch((CX1, kb - 0.15), 0.6, 0.3, boxstyle="round,pad=0,rounding_size=0.05", fc=FILL_HUB, ec=EDGE, lw=LW))
ax.text(CX1 + 0.75, kb, "class shown in panel a", fontsize=FS_TEXT, color=DARK, va="center")
ax.add_patch(FancyBboxPatch((3.7, kb - 0.15), 0.6, 0.3, boxstyle="round,pad=0,rounding_size=0.05", fc=FILL, ec=EDGE, lw=LW,
                            ls=(0, (3, 2))))
ax.text(3.85 + 0.6, kb, "class of another ontology", fontsize=FS_TEXT, color=DARK, va="center")
isa((8.0, kb), (8.9, kb))
ax.text(9.05, kb, "is a kind of", fontsize=FS_TEXT, color=DARK, va="center")

style.save(fig, OUT, "si_fig1")
print("wrote", OUT / "si_fig1.pdf")
