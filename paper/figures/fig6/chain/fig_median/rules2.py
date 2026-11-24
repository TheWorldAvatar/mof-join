"""P0-P4: finals under five 'other parent' rules, on out_median/ (median reference record per framework, one
origin per framework). Counts, release names and hypothetical entry names only. Run with the mof-descriptors venv (RDKit)."""
from pathlib import Path
import numpy as np, pandas as pd
from rdkit import Chem, RDLogger
RDLogger.DisableLog("rdApp.*")
G = Path(__file__).resolve().parent; F = G.parent; L = F.parents[3]
REL = L / "results/inputs_release_20261118"
M = pd.read_csv(REL / "_extra/mofid_entries.csv", usecols=["source", "native_key", "framework_id", "refcode", "topology", "nodes", "linkers"],
                dtype=str, keep_default_na=False)
fw_of_ref = M[M.refcode != ""].groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
arc = pd.read_csv(REL / "arc_mof_exp_final.csv", usecols=["Name", "post_combustion_vsa_mmol_g_uptake"], low_memory=False).drop_duplicates("Name").set_index("Name")
E = pd.read_csv(F / "out_highest/anchors_evidence.csv"); E["fw"] = E.refcode.str.upper().map(fw_of_ref)
c1fw = set(E.fw[E.C1 == True])
anc = sorted(set(E.fw.dropna()))
def label(f_):
    n = sorted({x.strip() for v in E[E.fw == f_].names.dropna() for x in str(v).split(";") if x.strip() and "[" not in x})
    return n
med, nrec = {}, {}
for f_ in anc:
    u = arc.loc[arc.index.intersection(M[(M.framework_id == f_) & (M.source == "arc")].native_key)].post_combustion_vsa_mmol_g_uptake.dropna()
    nrec[f_] = len(u); med[f_] = float(u.iloc[(u - u.median()).abs().argsort().iloc[0]]) if len(u) else np.nan
NN = {f_: set(zip(g.nodes, g.topology.str.split(",").str[0])) - {("", "")} for f_, g in M[M.framework_id.isin(anc)].groupby("framework_id")}
LK = {f_: {x for v in g.linkers for x in v.split(".") if x} for f_, g in M[M.framework_id.isin(anc)].groupby("framework_id")}
mol = {}
def m_(s):
    if s not in mol: mol[s] = Chem.MolFromSmiles(s)
    return mol[s]
c = pd.read_csv(F / "out_median/candidates.csv", low_memory=False)
for k in ("C3_own", "C2_near", "pores_open"):
    c[k] = c[k].astype(str).str.upper().eq("TRUE")
c["fw"] = c.refcode.astype(str).str.upper().map(fw_of_ref)
c = c[c.refcode.isin(set(E.refcode[E.C1 == True]))]
ent = M[M.source == "arc"].set_index("native_key")
near = c[c.C3_own & c.C2_near].copy()                    # P0 candidates; other rules only remove from these
def parents(r):
    if r.entry not in ent.index: return []
    nn = (ent.loc[r.entry, "nodes"], ent.loc[r.entry, "topology"].split(",")[0])
    return [g for g in anc if g != r.fw and nn in NN.get(g, set())]
def functionalises(by, g):
    news = [m_(s) for s in str(by).split("; ") if m_(s) is not None]
    return any(m_(p) is not None and n.HasSubstructMatch(m_(p)) for n in news for p in LK.get(g, set()))
rule = {"P0": [], "P1": [], "P2": [], "P3": [], "P4": []}
q = near.co2_candidate
for i, r in near.iterrows():
    ps = parents(r)
    beat = lambda g, f=1.5, d=0.5: (not np.isfinite(med.get(g, np.nan))) or (r.co2_candidate >= f * med[g] and r.co2_candidate >= med[g] + d)
    rule["P0"].append(True)
    rule["P1"].append(all(beat(g) for g in ps))
    rule["P2"].append(all(beat(g) for g in ps if g in c1fw))
    rule["P3"].append(all(beat(g) for g in ps if functionalises(r.by, g)))
    rule["P4"].append(all(beat(g, 1.0, 0.0) for g in ps))
for k, v in rule.items():
    near[k] = v
cs = pd.to_numeric(near.csd_hits, errors="coerce")
nm = {f_: (label(f_)[0] if label(f_) else f"fw {f_}") for f_ in anc}
nm[fw_of_ref["WIDQEG"]] = "MIL-47(V)"; nm[fw_of_ref["DOYBEA"]] = "Al fumarate (MIL-53(Al)-FA)"
for k in rule:
    s = near[near[k]]
    fin = s[cs.loc[s.index] == 0]
    mil = sorted(set(fin.entry) & {"DB5-hypotheticalMOF_1002301_0_0_3_13_7_0", "DB5-hypotheticalMOF_1002240_0_0_3_13_9_12"})
    print(f"{k}: near {s.entry.nunique()}, finals {fin.entry.nunique()} {fin.drop_duplicates('entry').fw.map(nm).value_counts().to_dict()}; "
          f"unsearched near {int(cs.loc[s.index].isna().sum())}; MIL-47(V) hMOFs final: {[e[19:26] for e in mil]}")
for e in ("DB5-hypotheticalMOF_1002301_0_0_3_13_7_0", "DB5-hypotheticalMOF_1002240_0_0_3_13_9_12"):
    r = near[near.entry == e].iloc[0]
    print(f"P3 parents of {e[:30]}: functionalised parents {[nm[g] for g in parents(r) if functionalises(r.by, g)]}; all parents {[nm[g] for g in parents(r)]}")
al = near[near.fw == fw_of_ref['DOYBEA']].iloc[0]
print(f"P3 Al methyl-BDC variant functionalised parents: {[nm[g] for g in parents(al) if functionalises(al.by, g)]}")
# frameworks with MIL-47(V)'s node and net, and the UiO family
for lab, key in (("MIL-47(V) node and net", fw_of_ref["WIDQEG"]), ("UiO-66 (RUBTAK03) node and net", fw_of_ref["RUBTAK03"])):
    print(f"\n## frameworks among the {len(anc)} anchors with the {lab}")
    for g in anc:
        if NN.get(g, set()) & NN.get(key, set()):
            print(f"  {nm[g]} | names {label(g)[:4]} | ARC-MOF records {nrec[g]} | reference (median) {med[g]:.2f} | C1 {g in c1fw} | linkers {sorted(LK.get(g, set()))[:2]}")
uio_like = [g for g in anc if any("UiO" in x or "Zr" in x for x in label(g))]
print("\nUiO-labelled frameworks:", {nm[g]: (nrec[g], round(med[g], 2) if np.isfinite(med[g]) else None, g in c1fw) for g in uio_like})
fin0 = near[(cs == 0)]
print("the near finals (P0) by framework with refcode-free names:", fin0.drop_duplicates("entry").groupby(fin0.fw.map(nm)).entry.apply(lambda s: sorted(x[:28] for x in s)[:7]).to_dict())
ev = E[E.fw.isin(set(fin0.fw))][["fw", "water_label", "measured_Td_C", "nist_isotherms", "C1_stability", "C1_co2"]]
ev["fw"] = ev.fw.map(nm); print("C1 evidence of those frameworks:", ev.to_dict("records"))
