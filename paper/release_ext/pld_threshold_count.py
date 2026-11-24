#!/usr/bin/env python3
"""Frameworks on each side of 3.3 A (kinetic diameter of CO2) for CSD against CoRE MOF 2019 and CoRE MOF 2025, on the
pairs of figures/si_numbers/pld_gap.py (its load() and its pairing, unchanged). Counts only.

Run (from the top folder), on the framework-join tables as figures/si_numbers/run.sh uses them:
    ~/.venvs/mof/bin/python release_ext/pld_threshold_count.py --csv-dir results/inputs_release_20261118_by_framework \
        --out results/figures_check_20261118/release_by_framework_extras
"""
import argparse, sys
from pathlib import Path

STACK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STACK / "figures" / "si_numbers"))
sys.path.insert(0, str(STACK / "figures"))
import pld_gap  # noqa: E402  (load(): one median PLD per refcode, or per framework code in the framework-join tables)

T = 3.3


def table(name, csd, core):
    lo_c, lo_o = csd < T, core < T
    cells = [("CSD below 3.3 Å, CoRE at or above", int((lo_c & ~lo_o).sum())),
             ("both below 3.3 Å", int((lo_c & lo_o).sum())),
             ("both at or above 3.3 Å", int((~lo_c & ~lo_o).sum())),
             ("CSD at or above 3.3 Å, CoRE below", int((~lo_c & lo_o).sum()))]
    rows = [f"### {name} ({len(csd):,} frameworks)", "", "| | CoRE below 3.3 Å | CoRE at or above 3.3 Å |", "|---|---:|---:|",
            f"| CSD below 3.3 Å | {cells[1][1]:,} | {cells[0][1]:,} |",
            f"| CSD at or above 3.3 Å | {cells[3][1]:,} | {cells[2][1]:,} |", ""]
    return rows, len(csd)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv-dir", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    csd, c19, c25 = pld_gap.load(a.csv_dir)
    pairs = csd.merge(c19, on="refcode", how="outer").merge(c25, on="refcode", how="outer")
    p19 = pairs.dropna(subset=["pld_csd", "pld_core2019"])
    p25 = pairs.dropna(subset=["pld_csd", "pld_core2025"])
    r19, n19 = table("CoRE MOF 2019 vs CSD", p19.pld_csd, p19.pld_core2019)
    r25, n25 = table("CoRE MOF 2025 vs CSD", p25.pld_csd, p25.pld_core2025)
    lines = ["# Pore-limiting diameter on either side of 3.3 Å (kinetic diameter of CO2)", "",
             f"Pairs as in figures/si_numbers/pld_gap.py (inputs: {a.csv_dir}): one PLD per framework and database, the "
             "median over its records (for CoRE MOF 2019 the all-solvent-removed and free-solvent-removed files "
             "together). Counts of frameworks only.", ""] + r19 + r25
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "pld_threshold_numbers.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"pairs: CoRE MOF 2019 vs CSD {n19:,}; CoRE MOF 2025 vs CSD {n25:,}")


if __name__ == "__main__":
    main()
