"""out_median_p2/: rule P2: C3 against the variant's own made framework (median record) AND against every
other made framework that meets C1 and has the same node and single-node net by release MOFid (its median record, same
database). Starts from out_median/ (median record, one origin per framework); only candidates.csv changes. Counts on screen."""
import shutil
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; L = HERE.parents[3]
S, D = HERE / "out_median", HERE / "out_median_p2"
REL = L / "results/inputs_release_20261118"
if D.exists(): shutil.rmtree(D)
shutil.copytree(S, D, ignore=shutil.ignore_patterns("candidates.csv"))
M = pd.read_csv(REL / "_extra/mofid_entries.csv", usecols=["source", "native_key", "framework_id", "refcode", "topology", "nodes"], dtype=str, keep_default_na=False)
fw_of_ref = M[M.refcode != ""].groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
arc = pd.read_csv(REL / "arc_mof_exp_final.csv", usecols=["Name", "post_combustion_vsa_mmol_g_uptake"], low_memory=False).drop_duplicates("Name").set_index("Name")
E = pd.read_csv(HERE / "out_highest/anchors_evidence.csv"); E["fw"] = E.refcode.str.upper().map(fw_of_ref)
c1fw = set(E.fw[E.C1 == True]); anc = set(E.fw.dropna())
med = {}
for f_ in anc:
    u = arc.loc[arc.index.intersection(M[(M.framework_id == f_) & (M.source == "arc")].native_key)].post_combustion_vsa_mmol_g_uptake.dropna()
    if len(u): med[f_] = float(u.iloc[(u - u.median()).abs().argsort().iloc[0]])
NN = {f_: set(zip(g.nodes, g.topology.str.split(",").str[0])) - {("", "")} for f_, g in M[M.framework_id.isin(anc)].groupby("framework_id")}
ent = {k: (n, t.split(",")[0]) for k, n, t in zip(M[M.source == "arc"].native_key, M[M.source == "arc"].nodes, M[M.source == "arc"].topology)}
c = pd.read_csv(S / "candidates.csv", low_memory=False)
c["_fw"] = c.refcode.astype(str).str.upper().map(fw_of_ref)
up_own = c.C3_uptake_only_own.astype(str).str.upper().eq("TRUE")
po = c.pores_open.astype(str).str.upper().eq("TRUE")
blocker = []
for e, f_, q, u in zip(c.entry, c._fw, c.co2_candidate, up_own):
    b = ""
    nn = ent.get(e)
    if u and nn and nn[0] and nn[1]:
        for g in sorted(c1fw):
            if g != f_ and g in med and nn in NN.get(g, set()) and not (q >= 1.5 * med[g] and q >= med[g] + 0.5):
                b = g; break
    blocker.append(b)
c["removed_by_measured_relative"] = blocker
c["C3_uptake_only"] = up_own & (c.removed_by_measured_relative == "")
c["C3"] = c.C3_uptake_only & po
print(f"clearly higher (own): {int(up_own.sum()):,} rows; with the measured-relatives test: {int(c.C3_uptake_only.sum()):,}; "
      f"C3 (open pores) own {int((up_own & po).sum()):,} -> P2 {int(c.C3.sum()):,}")
c.drop(columns="_fw").to_csv(D / "candidates.csv", index=False)
print("done")
