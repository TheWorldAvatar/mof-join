"""Shared look for the paper figures, following the RSC author guidelines (Chemical Science, Digital Discovery).

Each figure script does `import style` after importing matplotlib (it adds figures/ to sys.path first) and
saves with style.save(fig, out_dir, name).

What the guidelines ask (the font rule is from RSC templates and secondary guides):
  - width: single column 8.3 cm or double column 17.1 cm; height at most 23.3 cm; never more than a page
  - figures as TIFF at 600 dpi or more (PDF/EPS accepted but converted to TIFF); colour is free online and in print
  - text in Arial or Helvetica at 7-9 pt (RSC ChemDraw style: Helvetica 7 pt); avoid complex schematics
  - table of contents graphic (at revision): at most 8 cm x 4 cm, plus 1-2 sentences
Under WSL, Arial is read from the Windows fonts folder. If neither Helvetica nor Arial is found, a clone with
the same letter widths is used (Nimbus Sans for Helvetica, Liberation Sans for Arial) and a note is printed.
PDFs embed the font as TrueType, so the text stays editable.
"""
import glob

import matplotlib
from matplotlib import font_manager as fm

# RSC journals (Chemical Science, Digital Discovery): single and double column width, maximum height
SINGLE_CM, DOUBLE_CM, MAX_HEIGHT_CM = 8.3, 17.1, 23.3
SINGLE, DOUBLE, MAX_HEIGHT = SINGLE_CM / 2.54, DOUBLE_CM / 2.54, MAX_HEIGHT_CM / 2.54  # inches
GOLDEN = 1.618

for pattern in ("/mnt/c/Windows/Fonts/arial*.ttf", "/mnt/c/Windows/Fonts/Helvetica*.tt[fc]", "C:/Windows/Fonts/arial*.ttf",
                "/Library/Fonts/Arial*.ttf", "/System/Library/Fonts/Helvetica.ttc"):
    for f in glob.glob(pattern):
        try:
            fm.fontManager.addfont(f)
        except Exception:
            pass

_names = {f.name for f in fm.fontManager.ttflist}
FONT = next((n for n in ("Helvetica", "Arial", "Nimbus Sans", "Liberation Sans") if n in _names), "DejaVu Sans")
if FONT not in ("Helvetica", "Arial"):
    print(f"style: Helvetica and Arial not found, using {FONT} (same letter widths); make the final files where Arial is installed")

matplotlib.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": [FONT, "Helvetica", "Arial", "Nimbus Sans", "Liberation Sans", "DejaVu Sans"],
    "mathtext.fontset": "custom", "mathtext.rm": FONT, "mathtext.sf": FONT, "mathtext.cal": FONT, "mathtext.it": f"{FONT}:italic", "mathtext.bf": f"{FONT}:bold",
    "font.size": 7.5, "axes.titlesize": 8, "axes.labelsize": 7.5, "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 7, "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "pdf.fonttype": 42, "ps.fonttype": 42,
})


def save(fig, out, name, preview_dpi=300):
    """Write name.pdf (vector), name.tiff (600 dpi, what RSC asks for) and name.png (preview).
    Parts drawn with rasterized=True (the map hexagons and points) are written into the PDF at 600 dpi; without dpi
    they were written at the figure's 100 dpi and looked blurry.
    MSDE limits: when the tight box fits a column but the 0.02 in padding would take the page over it,
    the padding shrinks so the page is exactly the column width; the TIFF is written as RGB on white (no alpha); the
    saved page must be at most 17.1 cm wide and 23.3 cm high."""
    pad = 0.02
    tw = fig.get_tightbbox(fig.canvas.get_renderer()).width          # inches
    for limit in (SINGLE, DOUBLE):
        if tw <= limit + 0.002 and limit < tw + 2 * pad:           # 0.002 in (0.005 cm): rounding of the tight box
            pad = max(0.0, (limit - tw) / 2)
            break
    kw = dict(bbox_inches="tight", pad_inches=pad)
    fig.savefig(out / f"{name}.pdf", dpi=600, **kw)
    fig.savefig(out / f"{name}.tiff", dpi=600, pil_kwargs={"compression": "tiff_lzw"}, **kw)
    fig.savefig(out / f"{name}.png", dpi=preview_dpi, **kw)
    w, h = flatten_tiff(out / f"{name}.tiff")
    print(f"style: {name} {w:.2f} x {h:.2f} cm (padding {pad:.4f} in)")
    assert w <= DOUBLE_CM + 0.005, f"{name}: {w:.2f} cm wide, more than the double column ({DOUBLE_CM} cm)"
    assert h <= MAX_HEIGHT_CM + 0.005, f"{name}: {h:.2f} cm high, more than the page height ({MAX_HEIGHT_CM} cm)"


def flatten_tiff(path):
    """Rewrite a TIFF as RGB on white (no alpha), 600 dpi, LZW; return its size in cm."""
    from PIL import Image
    im = Image.open(path); im.load()
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA"); bg = Image.new("RGB", im.size, "white"); bg.paste(im, mask=im.split()[3]); im = bg
    im.save(path, compression="tiff_lzw", dpi=(600, 600))
    return im.size[0] / 600 * 2.54, im.size[1] / 600 * 2.54
