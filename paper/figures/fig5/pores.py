"""Pore sizes and density for every ARC-MOF structure, for the map of Figure 5 (public ARC-MOF data).

Reads geometric_properties.csv (Zeo++ output) from the ARC-MOF download (read only)
and writes entry, Di (largest included sphere), Df (largest free sphere, the pore-limiting diameter) and Density to
results/full_kernel_map/geometry_pores.csv.gz. Entry names match coords.csv.gz (file name without .cif).
Run from the top folder:
    python3 figures/fig5/pores.py --zip /path/to/ARC_MOF.zip
"""
import argparse, zipfile
from pathlib import Path

import pandas as pd

STACK = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--zip", type=Path, required=True)
ap.add_argument("--out", type=Path, default=STACK / "results/full_kernel_map/geometry_pores.csv.gz")
a = ap.parse_args()
G = pd.read_csv(zipfile.ZipFile(a.zip).open("geometric_properties.csv"), usecols=["filename", "Di", "Df", "Density"])
G["entry"] = G.filename.str.replace(r"\.cif$", "", regex=True)
G = G.drop_duplicates("entry")[["entry", "Di", "Df", "Density"]]
G.to_csv(a.out, index=False, float_format="%.5g")
print(f"{len(G):,} structures written to {a.out}")
