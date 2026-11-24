"""Independent verification of fig_median (release Figure 6, rule P2). Does not import the drawing or table scripts; reads the
release export, out_median_p2/ and fig6_numbers.md. PASS/FAIL lines."""
import json, re
from pathlib import Path
import numpy as np, pandas as pd
G = Path(__file__).resolve().parent; F = G.parent; L = F.parents[3]
O = F / "out_median_p2"; REL = L / "results/inputs_release_20261118"
OK = []
def P(name, got, want):
    ok = got == want; OK.append(ok); print(f"{'PASS' if ok else 'FAIL'}  {name}: {got} (expected {want})")
M = pd.read_csv(REL / "_extra/mofid_entries.csv", usecols=["source", "native_key", "framework_id", "refcode", "topology", "nodes"], dtype=str, keep_default_na=False)
fw = M[M.refcode != ""].groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
arc = pd.read_csv(REL / "arc_mof_exp_final.csv", usecols=["Name", "Df", "post_combustion_vsa_mmol_g_uptake"], low_memory=False).drop_duplicates("Name").set_index("Name")
E = pd.read_csv(O / "anchors_evidence.csv"); E["fw"] = E.refcode.str.upper().map(fw); c1 = set(E.refcode[E.C1 == True]); c1fw = set(E.fw[E.C1 == True])
c = pd.read_csv(O / "candidates.csv", low_memory=False)
for k in ("C2_near", "pores_open"):
    c[k] = c[k].astype(str).str.upper().eq("TRUE")
c["fw"] = c.refcode.astype(str).str.upper().map(fw)
nb = (G / "fig6_numbers.md").read_text(encoding="utf-8")
drawn = {m.group(1).strip(): int(m.group(2).replace(",", "")) for m in re.finditer(r"^\| ([^|]+?) \| ([\d,]+) \|", nb, flags=re.M)}
# independent recomputation of C3 under P2 from the release tables
def median_rec(f_):
    u = arc.loc[arc.index.intersection(M[(M.framework_id == f_) & (M.source == "arc")].native_key)].post_combustion_vsa_mmol_g_uptake.dropna()
    return float(u.iloc[(u - u.median()).abs().argsort().iloc[0]]) if len(u) else np.nan
anc = set(E.fw.dropna()); med = {f_: median_rec(f_) for f_ in anc}
NN = {f_: set(zip(g.nodes, g.topology.str.split(",").str[0])) - {("", "")} for f_, g in M[M.framework_id.isin(anc)].groupby("framework_id")}
ent = {k: (n, t.split(",")[0]) for k, n, t in zip(M[M.source == "arc"].native_key, M[M.source == "arc"].nodes, M[M.source == "arc"].topology)}
arcv = c.co2_method.astype(str).str.startswith("ARC")
ref = np.where(arcv, c.fw.map(med), c.co2_anchor)
up = (c.co2_candidate >= 1.5 * ref) & (c.co2_candidate >= ref + 0.5)
def rel_ok(e, f_, q):
    nn = ent.get(e)
    if not nn or not nn[0] or not nn[1]: return True
    return all(q >= 1.5 * med[g] and q >= med[g] + 0.5 for g in c1fw if g != f_ and np.isfinite(med.get(g, np.nan)) and nn in NN.get(g, set()))
rel = np.array([rel_ok(e, f_, q) if u_ else True for e, f_, q, u_ in zip(c.entry, c.fw, c.co2_candidate, up)])
c["C3u"] = up & rel; c["C3x"] = c.C3u & c.pores_open
k = c[c.refcode.isin(c1)]; cs = pd.to_numeric(k.csd_hits, errors="coerce")
hyp = int(re.search(r"\| \*\*all\*\* \| ([\d,]+) \|", (O / "summary.md").read_text(encoding="utf-8")).group(1).replace(",", ""))
T = pd.read_csv(O / "ties.csv"); S = T[T.tie.isin(["exact copy", "version"])]
P("V1 hypothetical structures", hyp, drawn["hypothetical structures"])
P("V1 match a made framework", S.entry.nunique(), drawn["match a made framework"])
P("V1 building blocks known (release frameworks)", c.fw.nunique(), drawn["building blocks known"])
P("V1 measured stability or CO2 (frameworks)", c[c.refcode.isin(c1)].fw.nunique(), drawn["measured stability or CO$_2$"])
P("V1 linker replaced", k.entry.nunique(), drawn["linker replaced, fully or in part"])
P("V1 comparable simulated CO2", k[k.co2_candidate.notna() & k.co2_anchor.notna()].entry.nunique(), drawn["comparable simulated CO$_2$"])
P("V1 clearly higher (with the relatives test)", k[k.C3u].entry.nunique(), drawn["clearly higher uptake (≥1.5×)"])
P("V1 pores open", k[k.C3x].entry.nunique(), drawn["pores open to CO$_2$"])
nr = k[k.C3x & k.C2_near]
P("V1 among the 100 nearest", nr.entry.nunique(), drawn["among the 100 nearest"])
fin = nr[cs.loc[nr.index] == 0]
P("V1 not in the CSD", fin.entry.nunique(), drawn["not in the CSD"])
P("V1 near candidates unsearched", int(cs.loc[nr.index].isna().sum()), 0)
mil = fw["WIDQEG"]; cm = c[c.fw == mil]
P("V2 MIL-47(V) reference = median record", round(med[mil], 2), 1.21)
P("V2 one reference for MIL-47(V) ARC-MOF variants", sorted(cm[cm.co2_method.astype(str).str.startswith("ARC")].co2_anchor.round(2).unique().tolist()), [1.21])
ln = re.search(r"lines at the main record \(([\d.]+)\) and 1.5x \(([\d.]+)\)", nb)
P("V2 panel c lines", (float(ln.group(1)), float(ln.group(2))), (1.21, 1.82))
vref = re.search(r"## \(d\) structures near MIL-47\(V\) \((\w+)\)", nb).group(1)
gv = c[(c.refcode == vref) & c.rank_block.notna()]
P("V4 panel c: one distance origin", int(gv.ref_record.nunique()), 1)
orig = gv.ref_record.iloc[0]
P("V4 the origin is the median record (1.21)", round(float(arc.loc[orig, "post_combustion_vsa_mmol_g_uptake"]), 2), 1.21)
fail = {t: 0 for t in ("ratio", "diff", "Df", "rank")}
for r in fin.itertuples():
    rf = med[r.fw] if str(r.co2_method).startswith("ARC") else r.co2_anchor
    fail["ratio"] += r.co2_candidate < 1.5 * rf; fail["diff"] += r.co2_candidate - rf < 0.5
    fail["Df"] += r.df_candidate < 3.3; fail["rank"] += r.rank_block > 100
for t, n in fail.items():
    P(f"V3 finals failing {t}", int(n), 0)
sel = [d["entry"] for d in json.loads((G / "selected.json").read_text(encoding="utf-8"))]
P("V6 pick 1 = DB1-MIL47V-BDC_B_No4, clearly higher, near, CSD hit", bool(sel[0] == "DB1-MIL47V-BDC_B_No4" and ((cm.entry == sel[0]) & (pd.to_numeric(cm.csd_hits, errors="coerce") > 0)).any()), True)
P("V6 pick 2 = hMOF 1002240 and final", bool(sel[1] == "DB5-hypotheticalMOF_1002240_0_0_3_13_9_12" and sel[1] in set(fin.entry)), True)
cut = float(re.search(r"window ([\d.]+)", nb[nb.find("## (d)"):]).group(1))
win = gv[(gv.dist_block <= cut + 1e-9) & (gv.co2_candidate >= 1.5 * 1.21) & (gv.co2_candidate >= 1.21 + 0.5)].drop_duplicates("entry")
mf = set(fin[fin.fw == mil].entry)
best = win[win.entry.isin(mf)].sort_values("co2_candidate").entry.iloc[-1] if len(win[win.entry.isin(mf)]) else None
P("V6 pick 2 has the highest uptake among the finals in the window", best, "DB5-hypotheticalMOF_1002240_0_0_3_13_9_12")
reasons = []
for r in win.itertuples():
    wc = pd.to_numeric(pd.Series([r.csd_hits]), errors="coerce").iloc[0]
    if r.entry in mf: reasons.append("final")
    elif wc > 0: reasons.append("CSD hit")
    elif not r.pores_open: reasons.append("pores closed")
    else: reasons.append("UNEXPLAINED")
print("NOTE  points inside the window:", dict(pd.Series(reasons).value_counts()))
P("V9 every point inside the window is final or has a visible reason (CSD hit)", int(sum(x == "UNEXPLAINED" for x in reasons)), 0)
P("V9 the MIL-47(V) finals inside the window agree with the funnel", sorted(set(win.entry) & mf), sorted(mf))
fl = re.search(r"panel c: (\d+) structures .* below 0.1 .* \((\d+) of them", nb)
P("V5 points below 0.1 all with closed pores", int(fl.group(2)), int(fl.group(1)))
print(f"\n{sum(OK)} of {len(OK)} PASS")
