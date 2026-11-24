"""C3 against three references, per anchor framework (filter of the existing candidates tables, no rerun). Counts and
uptakes of hypothetical/ARC-MOF records only; framework names from fig6.py's examples, others as letters."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; L = HERE.parents[3]
sys.path[:0] = [str(L / "paper_figures/fig6"), str(L / "paper_figures")]
import fig6  # noqa: E402
M = pd.read_csv(L / "results/inputs_release_20261118/_extra/mofid_entries.csv", usecols=["refcode", "framework_id"], dtype=str, keep_default_na=False)
M = M[M.refcode != ""]; fw = M.groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
names = {fw[r.upper()]: ex["name"] for ex in fig6.EXAMPLES.values() for r in ex["refcodes"] if r.upper() in fw}
let = {}
def nm(r):
    f = fw.get(str(r).upper(), "?")
    if f in names: return names[f]
    let.setdefault(f, "framework " + chr(65 + len(let))); return let[f]
cols = ["refcode", "entry", "co2_candidate", "co2_anchor", "C3", "pores_open", "C2_near", "csd_hits"]
c = pd.read_csv(HERE / "out/candidates.csv", usecols=cols, low_memory=False)
for k in ("C3", "pores_open", "C2_near"):
    c[k] = c[k].astype(str).str.upper().eq("TRUE")
c["fwid"] = c.refcode.astype(str).str.upper().map(fw)
near = c[c.C3 & c.C2_near]
order = near.groupby("fwid").entry.nunique().sort_values(ascending=False).index.tolist()
lab = {}
for f in order:
    lab[f] = names.get(f) or "framework " + chr(65 + sum(1 for v in lab.values() if v.startswith("framework")))
c = c[c.fwid.isin(order)].copy(); c["fw"] = c.fwid.map(lab)
keep = [lab[f] for f in order]
anc = c.groupby(["fw", "co2_anchor"]).size()
anc = pd.Series(anc.index.get_level_values(1), index=anc.index.get_level_values(0))
print("anchor records per framework (release run), uptake mmol/g:")
for f in keep:
    v = sorted(set(anc[anc.index == f].dropna().round(2).tolist()))
    print(f"  {f}: {len(v)} reference records: {v}")
ref_max = anc.groupby(level=0).max(); ref_med = anc.groupby(level=0).median()
csd = c.csd_hits
def passes(ref):
    return (c.co2_candidate >= 1.5 * ref) & (c.co2_candidate >= ref + 0.5) & c.pores_open
print("\n| framework | reference | C3 + open, among the 100 nearest (entries) | of these not in the CSD | unsearched |")
for lab, ref in (("(a) as coded: the tied record", c.co2_anchor), ("(b) highest record of the framework", c.fw.map(ref_max)),
                 ("(c) median record of the framework", c.fw.map(ref_med))):
    ok = passes(ref) & c.C2_near
    for f in keep:
        s = c[ok & (c.fw == f)]
        e = s.groupby("entry").csd_hits.min()
        print(f"| {f} | {lab} | {s.entry.nunique()} | {int((e == 0).sum())} | {int(e.isna().sum())} |")
# October run: the MIL-47(V) anchor records
o = pd.read_csv(L / "results/realised_hyp_release_mofid/candidates.csv", usecols=["refcode", "co2_anchor"], low_memory=False)
mil = fig6.EXAMPLES["mil47"]["refcodes"]
oa = o[o.refcode.isin(mil)].groupby("refcode").co2_anchor.first().dropna().round(2)
print(f"\nOctober run: MIL-47(V) anchor records {len(oa)}, uptakes {sorted(oa.tolist())}")
