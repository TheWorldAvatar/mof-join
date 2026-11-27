"""Table-of-contents graphic (JCIM 8.25 x 4.45 cm; RSC graphical abstract 8 x 4 cm takes the same layout).
The framework is MIL-47(V), the worked example of section 2.5; --mof mil53 gives the old MIL-53(Al) version.
Left: the framework (hofmann picture looking down the channels) and what three databases hold for it.
Right: schematic of the map: experimental frameworks as islands at the edge of the hypothetical sea, with the nearest
hypotheticals next to the highlighted framework (anchor_neighbours: 149 within r90 for MIL-47(V) WIDQEG; 69 for MIL-53(Al)).
Pores: one purple disc in every channel closed on all sides in the picture. The channel centres are found in the png
(white regions that do not touch the edge), the scale from their spacing and the cell lengths (read from the CIF when it
is there, else the numbers below), the diameter = CoRE MOF 2019 largest cavity diameter (LCD) of the refcode, read from
core2019final2.csv (--core-csv). --lcd sets it by hand.
Values for --values (all public sources):
  MIL-47(V): ARC-MOF DB12-JUMCOL_clean post-combustion CO2 1.15 mmol/g (simulated); NIST MIL-47 median 0.41 mmol/g at 0.15 bar
             (26 isotherms, 5 papers); pore = CoRE MOF 2019 PLD of WIDQEG (read from the table)
  MIL-53(Al): CoRE MOF 2019 and 2025 QONQEQ PLD 7.01 A; ARC-MOF DB12-QONQEQ_manual 5.07 mmol/g; NIST median 0.49 mmol/g at 0.15 bar
Font: Arial from the Windows fonts folder when it exists, otherwise Liberation Sans (same letter widths).
Run from the top folder: python3 figures/toc/toc.py   (needs pypdf for the vector PDF)
The defaults read the MIL-47(V) picture (png and pdf) from results/structures/ and write graphicalabstract_figure.pdf,
.png and .tiff next to this script (the paper source uses that name). The picture comes from the CSD structure; the
picture can be shared, the CIF stays on this machine."""
import argparse, csv, os, re, sys, numpy as np, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from pathlib import Path
from matplotlib import font_manager
from matplotlib.patches import Polygon, FancyBboxPatch, FancyArrowPatch
from scipy import ndimage

HERE = Path(__file__).resolve().parent; STACK = HERE.parents[1]
DROPBOX = Path("data/Final_data_used")   # provider tables, used only when --core-csv is not given
# name, refcode, picture, CIF (for the cell), cell lengths a b c in A if the CIF is not there, LCD fallback, tag values
MOFS = {
    "mil47": dict(name="MIL-47(V)", refcode="WIDQEG", pic=STACK / "results/structures/WIDQEG_hofmann", cif=STACK / "structures/cif/WIDQEG.cif",
                  cell=(6.818, 16.143, 13.939), lcd=None, arc="1.15", nist="0.41"),
    "mil53": dict(name="MIL-53(Al)", refcode="QONQEQ", pic=STACK / "results/structures_core2019/QONQEQ_manual_pacman_hofmann", cif=None,
                  cell=(6.608, 16.448, 13.375), lcd=7.41, arc="5.1", nist="0.49"),
}
ap = argparse.ArgumentParser(); ap.add_argument("--mof", choices=sorted(MOFS), default="mil47")
ap.add_argument("--picture", help="hofmann png (default: the framework's picture in results/)"); ap.add_argument("--out", default=str(HERE)); ap.add_argument("--name", default="graphicalabstract_figure")
ap.add_argument("--values", action="store_true", help="tags with numbers (default: what each database holds, no numbers)")
ap.add_argument("--no-pores", action="store_true", help="leave out the pore discs")
ap.add_argument("--lcd", type=float, help="pore disc diameter in A (default: CoRE MOF 2019 LCD from core2019final2.csv)")
ap.add_argument("--core-csv", type=Path, help="core2019final2.csv to read the LCD and PLD from")
ap.add_argument("--picture-pdf", default=None, help="vector hofmann PDF of the same view (default: next to the png); placed into the PDF output so the structure stays sharp")
a = ap.parse_args(); M = MOFS[a.mof]
a.picture = a.picture or f"{M['pic']}.png"
if not Path(a.picture).exists():
    sys.exit(f"{a.picture} not found: draw it first with structures/render_mof.py from a CIF of {M['refcode']} "
             "(the CoRE MOF 2019 file is open; the CSD file needs a CSD licence), or pass --picture")
a.picture_pdf = a.picture_pdf or (str(Path(a.picture).with_suffix(".pdf")) if Path(a.picture).with_suffix(".pdf").exists() else None)
font = "Liberation Sans"
for d in ["/mnt/c/Windows/Fonts", "C:/Windows/Fonts"]:
    if os.path.exists(f"{d}/arial.ttf"):
        for f in ["arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"]:
            if os.path.exists(f"{d}/{f}"): font_manager.fontManager.addfont(f"{d}/{f}")
        font = "Arial"; break
plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": [font, "Liberation Sans", "DejaVu Sans"], "mathtext.fontset": "custom",
                     "mathtext.rm": font, "mathtext.it": f"{font}:italic", "mathtext.bf": f"{font}:bold", "font.size": 6.25, "pdf.fonttype": 42})


def core_pores(refcode):
    """CoRE MOF 2019 LCD and PLD (A) of a refcode; median over its rows. None when no table or no row."""
    for p in [a.core_csv, STACK / "results/inputs_2026-10-27/core2019final2.csv", DROPBOX / "core2019final2.csv"]:
        if p and Path(p).exists():
            rows = [r for r in csv.DictReader(open(p, newline="", encoding="utf-8-sig"))
                    if (r.get("csd_refcode") or "").strip().upper() == refcode or (r.get("filename_x") or "").upper().startswith(refcode)]
            if not rows: print(f"{refcode}: no row in {p}"); return None
            val = lambda k: float(np.median([float(r[k]) for r in rows if (r.get(k) or "").strip()])) if any((r.get(k) or "").strip() for r in rows) else None
            print(f"{refcode}: CoRE MOF 2019 rows {[r.get('filename_x') for r in rows]}, LCD {val('LCD')}, PLD {val('PLD')} ({p})")
            return val("LCD"), val("PLD")
    print("core2019final2.csv not found (pass --core-csv or --lcd)"); return None


def cell_lengths():
    """Cell lengths a b c from the CIF when it is on this machine, else the stored numbers."""
    if M["cif"] and Path(M["cif"]).exists():
        txt = Path(M["cif"]).read_text(errors="ignore")
        L = [float(re.search(rf"_cell_length_{x}\s+([\d.]+)", txt).group(1)) for x in "abc"]
        print(f"cell from {M['cif']}: {L}"); return L
    return list(M["cell"])


def channels(img):
    """Centres (fractions of width, from the top of height) of the white regions closed on all sides, and the picture
    scale in fractions of the width per A, from the channel spacing (horizontal and vertical repeats of the rhombic net)."""
    wh = (img[..., :3] > 0.97).all(-1); lab, n = ndimage.label(wh); Hp, Wp = wh.shape
    edge = set(np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    size = ndimage.sum(wh, lab, range(1, n + 1)); inner = [i for i in range(1, n + 1) if i not in edge]
    if not inner: return [], None
    big = max(size[i - 1] for i in inner); keep = [i for i in inner if size[i - 1] > 0.25 * big]
    c = np.array([ndimage.center_of_mass(wh, lab, i)[::-1] for i in keep])          # (x, y) in pixels
    if len(c) < 2: print("only one closed channel: cannot read the scale; pass --no-pores"); return [], None
    d = c[:, None, :] - c[None]; dx, dy = np.abs(d[..., 0]), np.abs(d[..., 1]); tol = 0.05 * min(Hp, Wp)
    hx = dx[(dy < tol) & (dx > tol)]; vy = dy[dy > tol]
    L = cell_lengths(); k = int(np.argmin(L)); p, q = [L[i] for i in range(3) if i != k]
    scales = []                                                                       # pixels per A, from each repeat found
    if hx.size and vy.size:   # rhombic net: horizontal repeat = one cell length, vertical repeat (2 x row step) = the other
        h_rep, v_rep = hx.min(), 2 * vy.min()
        lh, lv = (p, q) if abs(v_rep / h_rep - q / p) < abs(v_rep / h_rep - p / q) else (q, p)
        scales = [h_rep / lh, v_rep / lv]
        print(f"channel repeats {h_rep:.0f} x {v_rep:.0f} px = {lh} x {lv} A: {scales[0]:.2f} and {scales[1]:.2f} px per A")
        if abs(scales[0] / scales[1] - 1) > 0.03: print("  WARNING: the two repeats disagree by more than 3%; check the picture and the cell")
    elif hx.size: scales = [hx.min() / max(p, q)]; print("one row of channels: scale from the horizontal repeat only")
    else: scales = [2 * vy.min() / max(p, q)]; print("one column of channels: scale from the vertical repeat only")
    print(f"{len(c)} closed channels found")
    return [(x / Wp, y / Hp) for x, y in c], float(np.mean(scales)) / Wp


EXP, HL, NB, SEA, INK = "#d1495b", "#fde725", "#21918c", "0.84", "0.1"   # experimental red as in the map figures; viridis yellow and teal
FS = 6.25                                                                    # body text size (pt); 7 overlaps at 8 x 4 cm, 6.5 touches
W, H = 8.0 / 2.54, 4.0 / 2.54; X = W / H                       # MSDE TOC: at most 8 x 4 cm (JCIM: 8.25 x 4.45)
fig = plt.figure(figsize=(W, H)); ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, X); ax.set_ylim(0, 1); ax.axis("off")

def blob(cx, cy, rx, ry, seed, n=240, wob=0.12):
    r = np.random.default_rng(seed); t = np.linspace(0, 2 * np.pi, n, endpoint=False); k = np.arange(1, 6)
    f = 1 + ((r.normal(0, wob, 5) / k)[:, None] * np.cos(k[:, None] * t + r.uniform(0, 2 * np.pi, 5)[:, None])).sum(0)
    return np.c_[cx + rx * f * np.cos(t), cy + ry * f * np.sin(t)]

# left: structure and three source tags
img = plt.imread(a.picture); h = 0.50; cx0 = 0.52; ybot = 0.385
if img.dtype != np.float32 and img.max() > 1: img = img / 255.0
if img.shape[2] == 3: img = np.dstack([img, np.ones(img.shape[:2])])
if h * img.shape[1] / img.shape[0] > 1.0: h = img.shape[0] / img.shape[1]       # keep the picture inside the tag column (width <= 1.0)
w = h * img.shape[1] / img.shape[0]
CH, per_a = ([], None) if a.no_pores else channels(img)                          # before the background is made transparent
img[(img[..., :3] > 0.97).all(-1), 3] = 0                                      # white background -> transparent, so the pores show through
pores = core_pores(M["refcode"]) if (a.lcd is None or a.values) else None
lcd = a.lcd or (pores[0] if pores and pores[0] else M["lcd"])
PORE = "#46327e"                                                               # same purple as "computed"
if CH and per_a and lcd:
    rp = (lcd / 2) * per_a * w
    print(f"pore discs: {len(CH)}, diameter {lcd:.2f} A")
    for fx, fy in CH:
        ax.add_patch(plt.Circle((cx0 - w / 2 + fx * w, ybot + (1 - fy) * h), rp, fc=PORE, ec="none", alpha=0.35, zorder=0.5))
elif not a.no_pores:
    print("no pore discs drawn (no closed channels, no scale or no LCD)")
ax.text(cx0, 0.985, M["name"], ha="center", va="top", fontsize=8.5, fontweight="bold", color=INK)
rows = [("CoRE MOF", "structure", "computed pores"), ("ARC-MOF", "CO$_2$ uptake", "simulated"), ("NIST", "CO$_2$ isotherms", "measured")]
if a.values:      # tags with one number each
    pld = pores[1] if pores and pores[1] else (7.01 if a.mof == "mil53" else None)
    rows = [("CoRE MOF", f"pore {pld:.1f} Å" if pld else "pore size", "computed"), ("ARC-MOF", f"CO$_2$ {M['arc']} mmol/g", "simulated"),
            ("NIST", f"CO$_2$ {M['nist']} mmol/g", "measured")]
KIND = {"measured": "#b03040", "simulated": "#1a7a75", "computed": "#46327e", "computed pores": "#46327e"}   # red = experiment (as the islands), teal = simulation (as the hypotheticals), viridis purple = computed from the structure
for i, (src, val, kind) in enumerate(rows):
    y = 0.305 - i * 0.12; c = KIND[kind]
    ax.add_patch(FancyBboxPatch((0.012, y - 0.05), 1.02, 0.10, boxstyle="round,pad=0,rounding_size=0.03", fc="white", ec=c, lw=0.9, zorder=3))
    ax.text(0.03, y - 0.021, src, fontsize=FS, fontweight="bold", va="baseline", color=INK, zorder=4)
    ax.text(0.345, y - 0.021, val, fontsize=FS, va="baseline", color=INK, zorder=4)
    ax.text(1.015, y - 0.021, kind, fontsize=FS, va="baseline", ha="right", color=c, fontweight="bold", zorder=4)

# right: schematic map
x0, y0, ww, hh = 1.06, 0.03, X - 1.07, 0.94
ax.add_patch(Polygon(blob(x0 + 0.60 * ww, y0 + 0.56 * hh, 0.40 * ww, 0.37 * hh, seed=3, wob=0.10), closed=True, fc=SEA, ec="none", zorder=1))
nb = np.array([[0.30, 0.46], [0.32, 0.36], [0.285, 0.55], [0.35, 0.50], [0.30, 0.28]]) * [ww, hh] + [x0, y0]
r = np.random.default_rng(7); pts = r.normal([x0 + 0.64 * ww, y0 + 0.56 * hh], [0.14 * ww, 0.13 * hh], (300, 2))
lab = np.array([x0 + 0.66 * ww, y0 + 0.66 * hh])                                   # keep specks away from the neighbours and the label
keep = (np.min(np.hypot(*(pts[:, None, :] - nb[None]).transpose(2, 0, 1)), 1) > 0.06) & (np.hypot(*(pts - lab).T) > 0.16)
ax.scatter(pts[keep, 0], pts[keep, 1], s=0.5, c="0.6", lw=0, zorder=2)
isl = [(0.15, 0.25, 0.065, 0.055), (0.28, 0.10, 0.055, 0.045), (0.42, 0.04, 0.045, 0.035), (0.08, 0.52, 0.05, 0.05)]
for i, (u, v, rx, ry) in enumerate(isl):
    ax.add_patch(Polygon(blob(x0 + u * ww, y0 + v * hh, rx * ww, ry * hh, seed=20 + i, wob=0.2), closed=True, fc=EXP, ec="none", zorder=3))
mx, my = x0 + 0.21 * ww, y0 + 0.40 * hh
ax.add_patch(Polygon(blob(mx, my, 0.075 * ww, 0.07 * hh, seed=24, wob=0.2), closed=True, fc=HL, ec=INK, lw=0.6, zorder=3))
ax.scatter(nb[:, 0], nb[:, 1], s=9, facecolors="white", edgecolors=NB, lw=0.8, zorder=4)
ax.text(x0 + 0.03 * ww, y0 + 0.92 * hh, "nearest\nhypotheticals", fontsize=FS, color=NB, fontweight="bold", va="top", ha="left", linespacing=1.0, zorder=5)
ax.add_patch(FancyArrowPatch((x0 + 0.15 * ww, y0 + 0.77 * hh), (nb[2, 0], nb[2, 1] + 0.025), arrowstyle="-", lw=0.6, color=NB, zorder=5))
ax.text(lab[0], lab[1], "hypothetical\nstructures", ha="center", va="center", fontsize=7, color="0.2", linespacing=1.0, zorder=5)
ax.text(x0 + 0.52 * ww, y0 + 0.02 * hh, "experimental\nframeworks", ha="left", va="bottom", fontsize=7, color="#b03040", fontweight="bold", linespacing=1.0, zorder=5)
ax.add_patch(FancyArrowPatch((cx0 + w / 2 + 0.005, 0.63), (mx - 0.075 * ww, my + 0.02), arrowstyle="-|>", mutation_scale=7, lw=0.7, color="0.25", connectionstyle="arc3,rad=-0.2", zorder=8))
# PDF: vector structure merged in with pypdf when a hofmann PDF is given (an embedded bitmap gets resampled and looks poor)
vector = False
if a.picture_pdf:
    try:
        from pypdf import PdfReader, PdfWriter, Transformation; import io
        buf = io.BytesIO(); fig.savefig(buf, format="pdf"); buf.seek(0)
        wr = PdfWriter(clone_from=buf); base = wr.pages[0]
        pic = PdfWriter(clone_from=a.picture_pdf).pages[0]
        cs = pic.get_contents(); data = cs.get_data()
        data = re.sub(rb"0 0 m\n[\d.]+ 0 l\n[\d.]+ [\d.]+ l\n0 [\d.]+ l\nh\n\s*f\n", b"", data, count=1)   # matplotlib's white background rectangle
        cs.set_data(data); pic.replace_contents(cs)
        pw, ph = float(pic.mediabox.width), float(pic.mediabox.height); sc = h * H * 72 / ph
        base.merge_transformed_page(pic, Transformation().scale(sc).translate(cx0 * H * 72 - pw * sc / 2, ybot * H * 72))
        wr.write(f"{a.out}/{a.name}.pdf"); vector = True
    except ImportError:
        print("pypdf not installed: PDF gets the bitmap instead")
ax.imshow(img, extent=(cx0 - w / 2, cx0 + w / 2, ybot, ybot + h), zorder=1, interpolation="antialiased")
outs = [("png", dict(dpi=600)), ("tiff", dict(dpi=600, pil_kwargs={"compression": "tiff_lzw"}))] + ([] if vector else [("pdf", dict(dpi=600))])
for ext, kw in outs:
    fig.savefig(f"{a.out}/{a.name}.{ext}", **kw)
from PIL import Image                                                        # MSDE: TIFF as RGB on white, no alpha
_t = Image.open(f"{a.out}/{a.name}.tiff"); _t.load()
if _t.mode == "RGBA":
    _b = Image.new("RGB", _t.size, "white"); _b.paste(_t, mask=_t.split()[3]); _t = _b
_t.save(f"{a.out}/{a.name}.tiff", compression="tiff_lzw", dpi=(600, 600))
print("written", a.out, M["name"], "font", font, "vector structure in PDF" if vector else "bitmap structure in PDF")
