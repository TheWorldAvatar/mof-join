"""Why does the fused cyclobutyl group give the highest median factor in SI Fig 3? Read only; P2 tables
(out_median_p2), release export, results/identity/facts (public hypothetical cells). Prints counts, release framework names,
hypothetical entry names and aggregates only."""
import re
from pathlib import Path
import numpy as np, pandas as pd
from rdkit import Chem
from rdkit.Chem.Descriptors import MolWt
G = Path(__file__).resolve().parent; F = G.parent; L = F.parents[3]
O = F / "out_median_p2"; REL = L / "results/inputs_release_20261118"
M = pd.read_csv(REL / "_extra/mofid_entries.csv", usecols=["source", "native_key", "framework_id", "refcode", "topology", "nodes", "linkers"], dtype=str, keep_default_na=False)
fw = M[M.refcode != ""].groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
arc = pd.read_csv(REL / "arc_mof_exp_final.csv", usecols=["Name", "Df", "Di", "gASA", "post_combustion_vsa_mmol_g_uptake"], low_memory=False).drop_duplicates("Name").set_index("Name")
E = pd.read_csv(O / "anchors_evidence.csv"); E["fw"] = E.refcode.str.upper().map(fw)
def names(f_): return sorted({x.strip() for v in E[E.fw == f_].names.dropna() for x in str(v).split(";") if x.strip() and "[" not in x})
def nm(f_): return {fw["WIDQEG"]: "MIL-47(V)", fw["DOYBEA"]: "Al fumarate"}.get(f_) or (names(f_)[0] if names(f_) else f"unnamed ({str(f_)[-4:]})")
c = pd.read_csv(O / "candidates.csv", low_memory=False)
k = pd.read_csv(O / "functionalisation/kinds.csv")
c = c.merge(k[["refcode", "source", "entry", "kind", "type", "groups"]], on=["refcode", "source", "entry"], how="left")
c["fwn"] = c.refcode.astype(str).str.upper().map(fw).map(nm)
openp = c.pores_open.map(lambda v: v is True or v == "True")
comp = c.co2_candidate.notna() & c.co2_anchor.notna()
dec = c.kind.isin(["substituents on same linker", "ring fused onto same linker"]) & comp
c["ratio"] = c.co2_candidate / c.co2_anchor
D = c[dec & openp].copy(); Dc = c[dec & ~openp].copy()
CB, ME, BZ, ET = "fused cyclobutyl (IRMOF-6)", "methyl", "fused benzo", "ethyl"
out = [f"SI Fig 3 table: {len(D)} decorated variants with comparable CO2 and open pores (check: 1,039)", ""]
def split(t, title):
    s = D[D.type == t]
    out.append(f"## {title}: {len(s)} variants, median {s.ratio.median():.2f}")
    g = s.groupby("fwn").agg(n=("entry", "size"), median_ratio=("ratio", "median"), ref=("co2_anchor", lambda v: ", ".join(f"{x:.2f}" for x in sorted(v.round(2).unique()))),
                             sources=("source", lambda v: ", ".join(f"{a} {b}" for a, b in v.value_counts().items())))
    out.append(g.sort_values("n", ascending=False).round(2).to_string()); out.append("")
    return s
s_cb = split(CB, "1. fused cyclobutyl by framework"); split(ME, "methyl by framework"); split(BZ, "fused benzo by framework")
# without the largest framework
top = s_cb.fwn.value_counts().index[0]
out.append(f"fused cyclobutyl without {top}: {(s_cb.fwn != top).sum()} variants, median {s_cb[s_cb.fwn != top].ratio.median():.2f}"); out.append("")
# 2. pores
def ref_val(r, col):
    rr = r.ref_record
    return arc.loc[rr, col] if isinstance(rr, str) and rr in arc.index else np.nan
for t, s in ((CB, D[D.type == CB]), (ME, D[D.type == ME])):
    s = s.copy()
    s["Di_c"] = [arc.loc[e, "Di"] if e in arc.index else np.nan for e in s.entry]
    s["Di_a"] = [ref_val(r, "Di") for r in s.itertuples()]
    s["Df_a2"] = [ref_val(r, "Df") for r in s.itertuples()]
    s["gASA_c"] = [arc.loc[e, "gASA"] if e in arc.index else np.nan for e in s.entry]
    s["gASA_a"] = [ref_val(r, "gASA") for r in s.itertuples()]
    dDf = s.df_candidate - s.df_anchor
    out.append(f"## 2. pores, {t} ({len(s)}; ARC-MOF {int(s.source.str.startswith('ARC').sum())}):")
    out.append(f"- Df variant median {s.df_candidate.median():.2f} A, reference (df_anchor) median {s.df_anchor.median():.2f}; median Df change {dDf.median():+.2f} A "
               f"(range {dDf.min():+.2f} to {dDf.max():+.2f}); Df 3.3-4.0 A: {int(s.df_candidate.between(3.3, 4.0).sum())}; Df > 4.5: {int((s.df_candidate > 4.5).sum())}")
    dDi = s.Di_c - s.Di_a
    out.append(f"- Di change (ARC-MOF variants with an ARC reference record, n={int(dDi.notna().sum())}): median {dDi.median():+.2f} A")
    out.append(f"- Spearman ratio vs Df: {s.ratio.corr(s.df_candidate, method='spearman'):.2f}; ratio vs Df change: {s.ratio.corr(dDf, method='spearman'):.2f}")
    hi = s[s.df_candidate > 4.5]; lo = s[s.df_candidate <= 4.0]
    out.append(f"- median ratio with Df > 4.5 A: {hi.ratio.median():.2f} (n={len(hi)}); with Df <= 4.0: {lo.ratio.median():.2f} (n={len(lo)})")
    ga = s.gASA_c / s.gASA_a
    out.append(f"- gravimetric accessible surface area, variant / reference (n={int(ga.notna().sum())}): median {ga.median():.2f}")
    out.append("")
# 3. pore test
cl = Dc[Dc.type == CB]
out.append(f"## 3. removed from the panel by the pore test (Df < 3.3): fused cyclobutyl {len(cl)}, median ratio {cl.ratio.median():.2f}; "
           f"by framework {cl.fwn.value_counts().to_dict()}; methyl {int((Dc.type == ME).sum())} (median {Dc[Dc.type == ME].ratio.median():.2f})")
out.append(f"   fused cyclobutyl before the pore test: {len(s_cb) + len(cl)}, median {pd.concat([s_cb.ratio, cl.ratio]).median():.2f}")
out.append("")
# 4. label: formula from the public cells (results/identity/facts)
facts = pd.concat([pd.read_csv(L / f"results/identity/facts/{n}.csv", usecols=["source", "entry", "formula", "volume", "n_atoms"]) for n in ("ARC_MOF_2025", "Boyd-Woo")])
facts = facts.drop_duplicates("entry").set_index("entry")
def parse(f_):
    d = {}
    for el, n in re.findall(r"([A-Z][a-z]?)(\d*)", str(f_)):
        d[el] = d.get(el, 0) + (int(n) if n else 1)
    return d
AW = {"C": 12.011, "H": 1.008, "O": 15.999, "N": 14.007, "F": 18.998, "Cl": 35.45, "Br": 79.904, "I": 126.90, "S": 32.06,
      "Zr": 91.224, "V": 50.942, "Al": 26.982, "Cu": 63.546, "Zn": 65.38, "Co": 58.933, "Ni": 58.693, "Mg": 24.305, "Fe": 55.845, "Mn": 54.938, "Cr": 51.996, "Ti": 47.867}
MET = {"Zr", "V", "Al", "Cu", "Zn", "Co", "Ni", "Mg", "Fe", "Mn", "Cr", "Ti", "Cd", "In", "Sc", "Ga"}
def lookup(n):
    for key in (n, re.sub(r"^DB\d+-", "", str(n))):
        if key in facts.index: return facts.loc[key]
    return None
ent = M[M.source == "arc"].drop_duplicates("native_key").set_index("native_key")
def rings(smi):
    m = Chem.MolFromSmiles(smi) if smi else None
    if m is None: return "?"
    ri = m.GetRingInfo(); return sorted({len(r) for r in ri.AtomRings() if not all(m.GetAtomWithIdx(a).GetIsAromatic() for a in r)}) or "aromatic only"
out.append("## 4. composition of fused-cyclobutyl variants against their framework's reference record (public cells)")
rows = []
pick = s_cb[s_cb.source.str.startswith("ARC") & s_cb.ref_record.notna()].sort_values("ratio", ascending=False).groupby("fwn").head(2)
for r in pick.itertuples():
    a, b = lookup(r.entry), lookup(r.ref_record)
    if a is None or b is None:
        rows.append(dict(framework=r.fwn, entry=r.entry, note="cell not in facts")); continue
    fa, fb = parse(a.formula), parse(b.formula)
    ma = [x for x in fa if x in MET]; mb = [x for x in fb if x in MET]
    if not ma or ma != mb: rows.append(dict(framework=r.fwn, entry=r.entry, note=f"metals {ma} vs {mb}")); continue
    s_ = fa[ma[0]] / fb[ma[0]]
    nlink = round(fb.get("C", 0) * s_ / 8) if r.fwn in ("UiO-66", "MIL-47(V)") else np.nan    # BDC parents: C8 per linker
    delta = {el: fa.get(el, 0) - fb.get(el, 0) * s_ for el in set(fa) | set(fb)}
    delta = {el: round(v, 2) for el, v in delta.items() if abs(v) > 1e-6}
    mass = lambda d: sum(AW.get(el, 0) * n for el, n in d.items())
    dens_a = mass(fa) / (a.volume * 0.6022); dens_b = mass(fb) / (b.volume * 0.6022)
    per = {el: round(v / nlink, 2) for el, v in delta.items()} if nlink == nlink and nlink else None
    smi = ent.loc[r.entry, "linkers"] if r.entry in ent.index else ""
    rows.append(dict(framework=r.fwn, entry=r.entry, ratio=round(r.ratio, 2), cell_change=delta, linkers_in_cell=nlink, per_linker=per,
                     mass_per_linker=round(mass(delta) / nlink, 2) if per else np.nan, density_ref=round(dens_b, 3), density_var=round(dens_a, 3),
                     mofid_linkers=smi, nonaromatic_ring_sizes=";".join(str(rings(x)) for x in smi.split(".")) if smi else ""))
R4 = pd.DataFrame(rows)
for r in R4.to_dict("records"):
    out.append("- " + "; ".join(f"{k_}: {v}" for k_, v in r.items() if not (isinstance(v, float) and np.isnan(v))))
out.append("  (expected per linker: fused cyclobutyl C2H2 = 26.04; fused saturated six-ring C4H6 = 54.09; dimethyl C2H4 = 28.05)")
out.append("")
# 5. ring or size: same framework, same added carbons without a ring
out.append("## 5. same framework: fused cyclobutyl (+C2H2, ring) vs ethyl (+C2H4) vs dimethyl (2x methyl, +C2H4) vs methyl (+CH2)")
D["sub"] = np.where(D.type == CB, "fused cyclobutyl", np.where((D.type == ET), "ethyl", np.where((D.type == ME) & (D.groups == "2x *C"), "dimethyl",
            np.where((D.type == ME) & (D.groups == "*C"), "methyl", None))))
t5 = D[D["sub"].notna()].groupby(["fwn", "sub"]).agg(n=("entry", "size"), median_ratio=("ratio", "median"), median_Df=("df_candidate", "median")).unstack("sub")
out.append(t5.round(2).to_string())
out.append("")
# also cyclobutyl alone (no second group) vs with a second group
s_cb2 = s_cb.assign(alone=s_cb.groups == "*CC*")
out.append(f"fused cyclobutyl alone (*CC*) {int(s_cb2.alone.sum())} variants, median {s_cb2[s_cb2.alone].ratio.median():.2f}; "
           f"with another group too (type exactly 'fused cyclobutyl' always alone in SI Fig 3: groups {s_cb.groups.value_counts().to_dict()})")
(G / "si3_cyclobutyl.out").write_text("\n".join(out) + "\n", encoding="utf-8"); print("\n".join(out))
