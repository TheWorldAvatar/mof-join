#!/usr/bin/env python3
"""How many metals experimental and hypothetical MOFs use, on the release: distinct metals and the effective number
(exp of the Shannon entropy of the metal shares), with the definitions of results/core2025_source_check/diversity_check.py
and metal_breakdown.py (the 57 / 15 and 19 / 5 in the text). Structures and metals exactly as figures/fig5/shares.py
(its load() and metal(), unchanged): experimental once per exact refcode, hypothetical once per source + entry; a structure
whose MOFid holds two or more metals is "two or more metals". Aggregates only.

Run (from the top folder):
    REL=results/inputs_release_20261118
    ~/.venvs/mof/bin/python release_ext/metal_variety_count.py --csv-dir $REL --identity $REL/_extra/fig2_identity.csv \
        --out results/figures_check_20261118/release_mofid/fig5
"""
import argparse, sys
from pathlib import Path
import numpy as np, pandas as pd

STACK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STACK / "figures"), str(STACK / "figures" / "fig5")]
from shares import load, ATOM, METALS, MIXED  # noqa: E402


def effective(s):
    p = s.value_counts(normalize=True)
    return float(np.exp(-(p * np.log(p)).sum()))


def metal_set(mofid):
    return {a for a in ATOM.findall(mofid.split(" MOFid-v1")[0]) if a in METALS}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv-dir", required=True, type=Path)
    ap.add_argument("--identity", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    E, H, _, _ = load(a.csv_dir, None, a.identity)
    e, h = E.metal[E.metal != ""], H.metal[H.metal != ""]

    # metals inside the mixed-metal structures: the same rows load() reads, keyed the same way
    df = pd.read_csv(a.identity, dtype=str, keep_default_na=False)
    df["exp"] = df.is_experimental.str.strip().str.upper().eq("TRUE")
    df["entry"] = df.mof.str.split("/").str[-1]
    df["metals"] = df.mofid.map(metal_set)
    x = df[df.exp].copy()
    x["key"] = np.where(x.refcode != "", "ref:" + x.refcode.str.strip().str.upper(), "rec:" + x.source + "|" + x.mof)
    mixed_e = set(e.index[e.eq(MIXED)])
    in_mixed_e = set().union(*x.loc[x.key.isin(mixed_e), "metals"]) if mixed_e else set()
    y = df[~df.exp].drop_duplicates(["source", "mof"])
    mixed_h = set(h.index[h.eq(MIXED)])
    yk = pd.MultiIndex.from_arrays([y.source, y.entry])
    in_mixed_h = set().union(*y.loc[yk.isin(mixed_h), "metals"]) if mixed_h else set()

    rows = []
    for side, s, inm in (("Experimental", e, in_mixed_e), ("Hypothetical", h, in_mixed_h)):
        single = set(s[s != MIXED])
        rows.append(dict(side=side, n=len(s), mixed=int(s.eq(MIXED).sum()), distinct=len(single),
                         eff=effective(s), eff_single=effective(s[s != MIXED]),
                         all_=len(single | inm), only_mixed=len(inm - single)))
    r = {d["side"]: d for d in rows}
    L = ["# Metal variety, experimental vs hypothetical (release; aggregates only)", "",
         f"Structures and metal rule of figures/fig5/shares.py (inputs: {a.csv_dir}, identity {a.identity}): "
         "experimental once per exact refcode (QMOF records without a refcode once per record), hypothetical once per "
         "source + entry; the metal is every bracketed metal atom of the MOFid SMILES, and a structure with two or more "
         "is counted as \"two or more metals\". Definitions of results/core2025_source_check/diversity_check.py: "
         "distinct metals are the single metals (the mixed category not counted); the effective number is exp of the "
         "Shannon entropy of the metal shares, with \"two or more metals\" as one category.", "",
         "| | Experimental | Hypothetical |", "|---|---:|---:|"]
    for lab, k, f in (("structures with a metal", "n", "{:,}"), ("of these, two or more metals", "mixed", "{:,}"),
                      ("distinct single metals", "distinct", "{}"),
                      ("effective number of metals (exp Shannon, mixed as one category)", "eff", "{:.1f}"),
                      ("effective number of metals, single-metal structures only", "eff_single", "{:.1f}"),
                      ("distinct metals, counting the metals of mixed-metal structures too", "all_", "{}"),
                      ("  of these, found only in mixed-metal structures", "only_mixed", "{}")):
        L.append(f"| {lab} | {f.format(r['Experimental'][k])} | {f.format(r['Hypothetical'][k])} |")
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "metal_variety_numbers.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
