"""C2 numbers: SI Fig 3 before (out_median_p2) and after leaving out radical-linker variants (out_si3_clean). Counts only."""
import re
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; F = H.parents[1]; L = F.parents[3]
REL = L / "results/inputs_release_20261118"
M = pd.read_csv(REL / "_extra/mofid_entries.csv", usecols=["framework_id", "refcode"], dtype=str, keep_default_na=False)
fw = M[M.refcode != ""].groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
ROWS = ["sulfonic acid", "ethyl", "fused benzo", "methyl", "methoxy", "fused cyclobutyl (IRMOF-6)", "hydroxy", "carboxylic acid", "amino", "formyl", "nitro", "cyano", "chloro", "fluoro", "bromo", "iodo"]
def table(O):
    c = pd.read_csv(O / "candidates.csv", low_memory=False); k = pd.read_csv(O / "functionalisation/kinds.csv")
    c = c.merge(k[["refcode", "source", "entry", "kind", "type"]], on=["refcode", "source", "entry"], how="left")
    op = c.pores_open.map(lambda v: v is True or v == "True")
    D = c[c.kind.isin(["substituents on same linker", "ring fused onto same linker"]) & c.co2_candidate.notna() & c.co2_anchor.notna() & op].copy()
    D["ratio"] = D.co2_candidate / D.co2_anchor; D["fw"] = D.refcode.astype(str).str.upper().map(fw); return D
B, A = table(F / "out_median_p2"), table(H / "out_si3_clean")
mil = fw["WIDQEG"]
out = [f"variants: before {len(B):,} ({B.fw.nunique()} frameworks, {B.refcode.nunique()} anchors), after {len(A):,} ({A.fw.nunique()} frameworks, {A.refcode.nunique()} anchors)",
       f"around MIL-47(V): before {B[B.fw == mil].ratio.median():.2f} over {int((B.fw == mil).sum())}, after {A[A.fw == mil].ratio.median():.2f} over {int((A.fw == mil).sum())}", "",
       "| group | n before | median before | n after | median after | shown after (n >= 4) |", "|---|---|---|---|---|---|"]
med = {}
for r in ROWS:
    b, a = B.ratio[B.type == r], A.ratio[A.type == r]; med[r] = (b.median(), a.median() if len(a) else np.nan)
    out.append(f"| {r} | {len(b)} | {b.median():.2f} | {len(a)} | {a.median():.2f} | {'yes' if len(a) >= 4 else 'NO'} |")
nb = (F / "fig_median/fig6_numbers.md").read_text(encoding="utf-8")
ms = [(m.group(1), m.group(2), float(m.group(3))) for m in re.finditer(r"^\| (UiO-66|MIL-53\(Al\)|MOF-5) \| ([a-z ]+?) \| ([\d.]+) \|", nb, flags=re.M)]
agree = lambda i: sum((np.log(v) > 0) == (np.log(med[g if g in med else g][i]) > 0) for _, g, v in ms if g in med)
out += ["", f"NIST measured ratios: {len(ms)}; same direction as the simulated group median (both above or both below 1): before {agree(0)}, after {agree(1)} of {sum(g in med for _, g, _ in ms)}"]
out += ["  " + "; ".join(f"{f} {g} {v:.2f} (sim {med[g][0]:.2f} -> {med[g][1]:.2f})" for f, g, v in ms if g in med)]
(H / "compare.out").write_text("\n".join(out) + "\n", encoding="utf-8"); print("\n".join(out))
