#!/usr/bin/env python3
"""Compare every redrawn figure with the final file. Both PDFs are rendered at 100 dpi (pdftoppm) and
compared pixel by pixel; PDF bytes are not compared because each PDF carries its creation date. Prints page sizes and
the share of pixels that differ, nothing from the figures themselves.
    cd paper
    python3 figures/compare_final.py            # after figures/run_all.sh
"""
import os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image, ImageChops
ROOT = Path(__file__).resolve().parents[1]
FINAL = ROOT / os.environ.get("FINAL", "results/final_figures_20261122")
REDRAW = ROOT / os.environ.get("REDRAW", "results/figures_redraw")
PAIRS = [("fig1", "fig1/fig1.pdf"), ("fig2", "fig2/fig2.pdf"), ("fig3", "fig3/fig3.pdf"), ("fig4", "fig4/fig4.pdf"),
         ("fig5", "fig5/fig5.pdf"), ("fig6", "fig6/fig6.pdf"), ("si_fig1", "si_fig1/si_fig1.pdf"), ("si_fig2", "si_fig2/si_fig2.pdf"),
         ("si_fig3", "si_fig3/si_fig3.pdf"), ("si_fig4", "si_fig4/si_fig4.pdf"), ("graphicalabstract_figure", "toc/graphicalabstract_figure.pdf")]
POPPLER = shutil.which("pdftoppm") and shutil.which("pdfinfo")
def size(pdf):
    if not POPPLER:                      # page size from the MediaBox of the first page
        m = re.search(rb"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", Path(pdf).read_bytes())
        return f"{(float(m[3]) - float(m[1])) * 2.54 / 72:.2f} x {(float(m[4]) - float(m[2])) * 2.54 / 72:.2f} cm" if m else "?"
    for line in subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout.splitlines():
        if line.startswith("Page size:"):
            w, h = line.split(":", 1)[1].split("pts")[0].split(" x ")
            return f"{float(w) * 2.54 / 72:.2f} x {float(h) * 2.54 / 72:.2f} cm"
    return "?"
def raster(pdf, tmp, tag):
    if not POPPLER:                      # no poppler: the PNG that style.save writes next to each PDF
        png = Path(pdf).with_suffix(".png")
        return Image.open(png).convert("RGB") if png.exists() else None
    base = Path(tmp) / tag
    subprocess.run(["pdftoppm", "-r", "100", "-singlefile", "-png", str(pdf), str(base)], check=True, stderr=subprocess.DEVNULL)
    return Image.open(str(base) + ".png").convert("RGB")
rows, same = [], 0
with tempfile.TemporaryDirectory() as tmp:
    for name, rel in PAIRS:
        a, b = FINAL / f"{name}.pdf", REDRAW / rel
        if not b.exists():
            rows.append((name, size(a), "-", "NOT REDRAWN")); continue
        ia, ib = raster(a, tmp, name + "_final"), raster(b, tmp, name + "_redraw")
        if ia is None or ib is None:
            rows.append((name, size(a), size(b), "no PNG to compare (install poppler-utils)")); continue
        if ia.size != ib.size:
            rows.append((name, size(a), size(b), "DIFFERENT SIZE")); continue
        diff = ImageChops.difference(ia, ib).convert("L").point(lambda v: 255 if v else 0)
        n = diff.histogram()[255]; share = n / (ia.size[0] * ia.size[1])
        verdict = "identical" if n == 0 else f"differs in {share:.2%} of pixels"
        same += n == 0
        rows.append((name, size(a), size(b), verdict))
out = ["# Redrawn figures against the final folder", "", f"final: {FINAL}; redrawn: {REDRAW}", "",
       "| figure | final | redrawn | result |", "|---|---|---|---|"] + [f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} |" for r in rows]
out += ["", f"{same} of {len(PAIRS)} identical " + ("at 100 dpi." if POPPLER else "(PNG copies; poppler-utils not installed).")]
(REDRAW / "compare_final.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print("\n".join(out))
