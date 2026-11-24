"""Independent check of fig_highest (release Figure 6, MIL-47(V), highest-record rule): recompute every funnel row and
the MIL-47(V) panels from out_highest/ and compare with what fig6_numbers.md says was drawn. Counts only; PASS/FAIL lines."""
import json, re, sys
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent; L = HERE.parents[3]
O, G = HERE / "out_highest", HERE / "fig_highest"
res = []
def check(name, got, want):
    ok = (got == want) if not isinstance(want, float) else abs(got - want) < 0.006
    res.append(ok); print(f"{'PASS' if ok else 'FAIL'}  {name}: recomputed {got}, drawn/expected {want}")
nb = (G / "fig6_numbers.md").read_text(encoding="utf-8")
drawn = {m.group(1).strip(): int(m.group(2).replace(",", "")) for m in re.finditer(r"^\| ([^|]+?) \| ([\d,]+) \|", nb, flags=re.M)}
M = pd.read_csv(L / "results/inputs_release_20261118/_extra/mofid_entries.csv", usecols=["refcode", "framework_id"], dtype=str, keep_default_na=False)
M = M[M.refcode != ""]; fw = M.groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
c = pd.read_csv(O / "candidates.csv", low_memory=False)
for k in ("C2_near", "C3", "C3_uptake_only", "pores_open"):
    c[k] = c[k].astype(str).str.upper().eq("TRUE")
E = pd.read_csv(O / "anchors_evidence.csv"); c1 = set(E.refcode[E.C1 == True])
T = pd.read_csv(O / "ties.csv"); S = T[T.tie.isin(["exact copy", "version"])]
hyp = int(re.search(r"\| \*\*all\*\* \| ([\d,]+) \|", (O / "summary.md").read_text(encoding="utf-8")).group(1).replace(",", ""))
# --- panel a
check("hypothetical structures", hyp, drawn["hypothetical structures"])
check("match a made framework", S.entry.nunique(), drawn["match a made framework"])
fws = lambda refs: len({fw.get(str(r).upper(), r) for r in set(refs)})
check("building blocks known (release frameworks)", fws(c.refcode), drawn["building blocks known"])
check("measured stability or CO2 (frameworks)", fws(set(c.refcode) & c1), drawn["measured stability or CO$_2$"])
k = c[c.refcode.isin(c1)]
comp = k[k.co2_candidate.notna() & k.co2_anchor.notna()]
check("linker replaced", k.entry.nunique(), drawn["linker replaced, fully or in part"])
check("comparable simulated CO2", comp.entry.nunique(), drawn["comparable simulated CO$_2$"])
check("clearly higher uptake", k[k.C3_uptake_only].entry.nunique(), drawn["clearly higher uptake (≥1.5×)"])
check("pores open", k[k.C3].entry.nunique(), drawn["pores open to CO$_2$"])
near = k[k.C3 & k.C2_near]
check("among the 100 nearest", near.entry.nunique(), drawn["among the 100 nearest"])
fin = near[pd.to_numeric(near.csd_hits, errors="coerce") == 0]
check("not in the CSD", fin.entry.nunique(), drawn["not in the CSD"])
check("near candidates left unsearched", int(pd.to_numeric(near.csd_hits, errors="coerce").isna().sum()), 0)
# --- rule consistency: C3 = >=1.5x and +0.5 over the reference, pores open; reference from the same method
up = (c.co2_candidate >= 1.5 * c.co2_anchor) & (c.co2_candidate >= c.co2_anchor + 0.5)
check("C3_uptake_only equals the 1.5x / +0.5 rule on every row", int((up != c.C3_uptake_only).sum()), 0)
check("C3 equals uptake rule and open pores on every row", int(((up & c.pores_open) != c.C3).sum()), 0)
# --- MIL-47(V)
mil = {fw[r] for r in ("WIDQEG", "JUMCOL") if r in fw}
m = c[c.refcode.astype(str).str.upper().map(fw).isin(mil)]
arc = m[m.co2_method.astype(str).str.startswith("ARC")]
check("MIL-47(V) anchors meet C1 (per framework)", bool(set(m.refcode) <= c1), True)
check("MIL-47(V) ARC-MOF reference (highest record)", round(float(arc.co2_anchor.max()), 2), 1.21)
check("one ARC-MOF reference value for all MIL-47(V) ARC variants", int(arc.co2_anchor.round(4).nunique()), 1)
mf = fin[fin.refcode.astype(str).str.upper().map(fw).isin(mil)]
check("MIL-47(V) final variants", mf.entry.nunique(), 3)
check("MIL-47(V) finals at >= 1.5x of 1.21 and open pores", int(((mf.co2_candidate >= 1.815) & mf.pores_open).sum()), len(mf))
sel = json.loads((G / "selected.json").read_text(encoding="utf-8"))
p1, p2 = sel[0]["entry"], sel[1]["entry"]
r1 = m[m.entry == p1]; r2 = m[m.entry == p2]
check("pick 1 is clearly higher and among the 100 nearest", bool((r1.C3 & r1.C2_near).any()), True)
check("pick 1 is already made (CSD hit)", bool((pd.to_numeric(r1.csd_hits, errors="coerce") > 0).any()), True)
check("pick 2 is a final variant", bool(p2 in set(mf.entry)), True)
d = re.search(r"lines at the main record \(([\d.]+)\) and 1.5x \(([\d.]+)\)", nb)
check("panel c made-framework line", float(d.group(1)), 1.21); check("panel c 1.5x line", float(d.group(2)), 1.82)
nn = pd.read_csv(O / "nearest_k.csv"); nm = nn[nn.refcode.astype(str).str.upper().map(fw).isin(mil)]
check("nearest_k reference uptake for MIL-47(V) = 1.21", round(float(nm.anchor_co2_uptake.dropna().iloc[0]), 2), 1.21)
fl = re.search(r"panel c: (\d+) structures .* below 0.1 .* \((\d+) of them", nb)
check("panel c points not shown all have closed pores", int(fl.group(2)), int(fl.group(1)))
check("si_fig3 drawn from this run (file present)", (G / "si_fig3.pdf").exists(), True)
print(f"\n{sum(res)} of {len(res)} checks pass")
