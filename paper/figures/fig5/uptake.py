"""Copy ARC-MOF's simulated uptakes for the structures on the Figure 5 map, so the map can be
coloured by them (panel a). Public ARC-MOF data (process.csv.gz, the file anchors/full_kernel_map.py reads); no CSD data.

Run once from the top folder, after anchors/full_kernel_map.py:
    python3 figures/fig5/uptake.py --data ../mof-descriptors/data/full

Writes results/full_kernel_map/uptake.csv.gz: entry plus the four simulated properties the map was fitted on
(same process and column names as full_kernel_map.py), and prints how many map entries have each.
"""
import argparse
from pathlib import Path

import pandas as pd

STACK = Path(__file__).resolve().parents[2]
TARGETS = [("post-combustion-vsa", "mmol/g_working_capacity", "co2_post_combustion"),
           ("post-combustion-vsa", "selectivity", "co2_n2_selectivity"),
           ("pre-combustion-40-40", "mmol/g_working_capacity", "co2_pre_combustion"),
           ("methane-storage-psa", "mmol/g_working_capacity", "ch4_storage")]

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--data", type=Path, default=STACK.parent / "mof-descriptors/data/full", help="folder with process.csv.gz")
ap.add_argument("--coords", type=Path, default=STACK / "results/full_kernel_map/coords.csv.gz")
ap.add_argument("--out", type=Path, default=STACK / "results/full_kernel_map/uptake.csv.gz")
a = ap.parse_args()
if not (a.data / "process.csv.gz").exists():
    raise SystemExit(f"{a.data / 'process.csv.gz'} not found: pass --data with the folder full_kernel_map.py read")

C = pd.read_csv(a.coords, usecols=["entry"])
P = pd.read_csv(a.data / "process.csv.gz")
U = C.copy()
for process, column, name in TARGETS:
    U[name] = U.entry.map(P[P.process == process].drop_duplicates("entry").set_index("entry")[column])
U.to_csv(a.out, index=False)
print(f"{len(U):,} map entries; with a value: " + ", ".join(f"{n} {U[n].notna().sum():,}" for _, _, n in TARGETS))
print(f"written {a.out}")
