"""B1, B2, B4, C, counts only; selection = the clean SI Fig 3 (out_si3_clean) and the P2 tables."""
import re
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; F = H.parents[1]; L = F.parents[3]; O = F / "out_median_p2"; C = H / "out_si3_clean"
REL = L / "results/inputs_release_20261118"
M = pd.read_csv(REL / "_extra/mofid_entries.csv", usecols=["source", "framework_id", "refcode", "topology", "nodes"], dtype=str, keep_default_na=False)
fw = M[M.refcode != ""].groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
E = pd.read_csv(O / "anchors_evidence.csv"); E["fw"] = E.refcode.str.upper().map(fw)
def names(f_): return sorted({x.strip() for v in E[E.fw == f_].names.dropna() for x in str(v).split(";") if x.strip() and "[" not in x})
def nm(f_): return {fw["WIDQEG"]: "MIL-47(V)", fw["DOYBEA"]: "Al fumarate"}.get(f_) or (names(f_)[0] if names(f_) else f"unnamed ({str(f_)[-4:]})")
def desc(f_):
    g = M[M.framework_id == f_]; met = sorted(set(re.findall(r"\[([A-Z][a-z]?)", " ".join(g.nodes))) - {"O", "H", "C", "N"})
    top = g.topology.str.split(",").str[0].replace("", np.nan).dropna()
    return f"metal {'/'.join(met[:3]) or '?'}, net {top.mode().iloc[0] if len(top) else '?'}"
rad = pd.read_csv(H / "radical_entries.csv"); radical = set(rad.entry[(rad.by_flag == "radical") | (rad.mofid_flag == "radical")])
# B1 per anchor on the clean selection
c = pd.read_csv(C / "candidates.csv", low_memory=False); k = pd.read_csv(O / "functionalisation/kinds.csv", usecols=["refcode", "source", "entry", "kind", "type"])
c = c.merge(k, on=["refcode", "source", "entry"], how="left")
D = c[c.kind.isin(["substituents on same linker", "ring fused onto same linker"]) & c.co2_candidate.notna() & c.co2_anchor.notna() & c.pores_open.map(lambda v: v is True or v == "True")].copy()
D["ratio"] = D.co2_candidate / D.co2_anchor; D["fw"] = D.refcode.astype(str).str.upper().map(fw)
pa = D.groupby("fw").ratio.agg(["size", "median"]).sort_values("median")
out = [f"B1 clean SI Fig 3: {len(D)} variants; per framework (n, median): " + "; ".join(f"{nm(f_)} [{desc(f_)}] {int(r['size'])}, {r['median']:.2f}" for f_, r in pa.iterrows())]
p5 = pa[pa["size"] >= 5]
out.append(f"  lowest median with >= 5 variants: {nm(p5.index[0])} [{desc(p5.index[0])}] {p5['median'].iloc[0]:.2f} over {int(p5['size'].iloc[0])}; range of medians (n >= 5) {p5['median'].min():.2f}-{p5['median'].max():.2f}; all anchors {pa['median'].min():.2f}-{pa['median'].max():.2f}")
# B2 single new linker meeting C3, measured frameworks
c2 = pd.read_csv(O / "candidates.csv", low_memory=False)
for k_ in ("C3",): c2[k_] = c2[k_].astype(str).str.upper().eq("TRUE")
c2 = c2[c2.refcode.isin(set(E.refcode[E.C1 == True]))].merge(k[["refcode", "entry", "kind"]].drop_duplicates(["refcode", "entry"]), on=["refcode", "entry"], how="left")
x = c2[c2.C3 & ~c2.by.astype(str).str.contains(";")]
dec = x.kind.isin(["substituents on same linker", "ring fused onto same linker"])
for lab, g in (("functionalised", x[dec]), ("replaced", x[~dec])):
    g = g.drop_duplicates("entry"); gc = g[~g.entry.isin(radical)]
    f = lambda h: f"{len(h)}, median ratio {np.nanmedian(h.co2_candidate / h.co2_anchor):.2f}, median block rank {np.nanmedian(h.rank_block):,.0f}"
    out.append(f"B2 {lab}: with radical-linker variants {f(g)}; without {f(gc)}")
# B4
c3 = pd.read_csv(O / "candidates.csv", low_memory=False)
for k_ in ("C2_near", "C3", "C3_uptake_only"): c3[k_] = c3[k_].astype(str).str.upper().eq("TRUE")
kk = c3[c3.refcode.isin(set(E.refcode[E.C1 == True]))]
cnt = lambda s: (s.entry.nunique(), s[s.entry.isin(radical)].entry.nunique())
out.append(f"B4 radical-atom linker (radical only): linker replaced {cnt(kk)}; clearly higher {cnt(kk[kk.C3_uptake_only])}; pores open {cnt(kk[kk.C3])}; near {cnt(kk[kk.C3 & kk.C2_near])}")
(H / "b_numbers.out").write_text("\n".join(out) + "\n", encoding="utf-8"); print("\n".join(out))
