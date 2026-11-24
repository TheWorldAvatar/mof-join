from pathlib import Path
import pandas as pd
H = Path(__file__).resolve().parent; F = H.parents[1]; O = F / "out_median_p2"; C_ = H / "out_si3_clean"
c = pd.read_csv(C_ / "candidates.csv", low_memory=False); k = pd.read_csv(O / "functionalisation/kinds.csv", usecols=["refcode", "source", "entry", "kind", "type"])
c = c.merge(k, on=["refcode", "source", "entry"], how="left")
D = c[c.kind.isin(["substituents on same linker", "ring fused onto same linker"]) & c.co2_candidate.notna() & c.co2_anchor.notna() & c.pores_open.map(lambda v: v is True or v == "True")].copy()
D["ratio"] = D.co2_candidate / D.co2_anchor
d = D[D.duplicated(["source", "entry"], keep=False)]
print("rows", len(D), "unique", D.drop_duplicates(["source", "entry"]).shape[0], "dup rows", len(d), "entries", d.entry.nunique())
g = d.groupby(["source", "entry"]).agg(n=("refcode", "size"), refs=("refcode", "nunique"), ratios=("ratio", lambda s: s.round(2).nunique()), types=("type", "nunique"), rep=("replaced", "nunique"))
print(g.describe().loc[["count", "mean", "max"]].round(2).to_string()); print(d.groupby("type").entry.nunique().to_dict())
print("anchor columns differ:", (d.groupby(["source", "entry"]).co2_anchor.nunique() > 1).sum(), "| replaced differs:", (g.rep > 1).sum())
