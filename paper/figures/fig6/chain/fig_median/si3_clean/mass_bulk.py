"""Bulk cell-mass test of the clean SI Fig 3 (957 variants). For each variant: change of the cell composition per
metal atom against its reference record (public cells, results/identity/facts) fitted as a non-negative combination of the
per-linker changes the MOFid new linker(s) imply against the replaced linker. Confirmed = max residual <= 0.05 atoms per metal
and a non-zero fit. Also: share of linkers replaced (fit / linkers per metal of the reference). Names and counts only."""
import re
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import nnls
from rdkit import Chem, RDLogger
from rdkit.Chem.rdMolDescriptors import CalcMolFormula
RDLogger.DisableLog("rdApp.*")
H = Path(__file__).resolve().parent; F = H.parents[1]; L = F.parents[3]; O = F / "out_median_p2"; C_ = H / "out_si3_clean"
REL = L / "results/inputs_release_20261118"
M = pd.read_csv(REL / "_extra/mofid_entries.csv", usecols=["framework_id", "refcode"], dtype=str, keep_default_na=False)
fw = M[M.refcode != ""].groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
E = pd.read_csv(O / "anchors_evidence.csv"); E["fw"] = E.refcode.str.upper().map(fw)
def names(f_): return sorted({x.strip() for v in E[E.fw == f_].names.dropna() for x in str(v).split(";") if x.strip() and "[" not in x})
def nm(f_): return {fw["WIDQEG"]: "MIL-47(V)", fw["DOYBEA"]: "Al fumarate"}.get(f_) or (names(f_)[0] if names(f_) else f"unnamed ({str(f_)[-4:]})")
facts = pd.concat([pd.read_csv(L / f"results/identity/facts/{n}.csv", usecols=["entry", "formula", "n_atoms"]) for n in ("ARC_MOF_2025", "Boyd-Woo", "QMOF_2025", "MOFx-DB_Tobacco") if (L / f"results/identity/facts/{n}.csv").exists()])
facts = facts[~facts.entry.duplicated()].set_index("entry")
MET = {"Zr", "V", "Al", "Zn", "Cu", "Co", "Ni", "Mg", "Fe", "Mn", "Cr", "Ti", "Cd", "In", "Sc", "Ga"}
def pm(n):
    for key in (n, re.sub(r"^DB\d+-", "", str(n))):
        if key in facts.index:
            r = facts.loc[key]; d = {el: int(c) if c else 1 for el, c in re.findall(r"([A-Z][a-z]?)(\d*)", str(r.formula))}
            k = r.n_atoms / sum(d.values()); full = {el: v * k for el, v in d.items()}
            met = [el for el in full if el in MET]
            return {el: v / full[met[0]] for el, v in full.items()} if len(met) == 1 else None
    return None
def fd(smi):
    m = Chem.MolFromSmiles(str(smi).replace("[O-]", "O"), sanitize=False)
    if m is None: return None
    try: m.UpdatePropertyCache(strict=False); m = Chem.AddHs(m)
    except Exception: return None
    d = {}
    for a in m.GetAtoms(): d[a.GetSymbol()] = d.get(a.GetSymbol(), 0) + 1
    return d
c = pd.read_csv(C_ / "candidates.csv", low_memory=False); k = pd.read_csv(O / "functionalisation/kinds.csv", usecols=["refcode", "source", "entry", "kind", "type", "groups"])
c = c.merge(k, on=["refcode", "source", "entry"], how="left")
D = c[c.kind.isin(["substituents on same linker", "ring fused onto same linker"]) & c.co2_candidate.notna() & c.co2_anchor.notna() & c.pores_open.map(lambda v: v is True or v == "True")].copy()
D["ratio"] = D.co2_candidate / D.co2_anchor; D["fwn"] = D.refcode.astype(str).str.upper().map(fw).map(nm)
D = D.drop_duplicates(["source", "entry"])
res = []
for r in D.itertuples():
    a = pm(r.entry); b = pm(r.ref_record) if isinstance(r.ref_record, str) else None
    rep = fd(r.replaced); news = [fd(x) for x in str(r.by).split("; ")]
    if a is None or b is None or rep is None or any(x is None for x in news):
        res.append(dict(entry=r.entry, status="no cell or SMILES")); continue
    els = sorted(set(a) | set(b) | set(rep) | set().union(*news) - MET)
    els = [e_ for e_ in els if e_ not in MET]
    obs = np.array([a.get(e_, 0) - b.get(e_, 0) for e_ in els])
    A = np.array([[n.get(e_, 0) - rep.get(e_, 0) for n in news] for e_ in els])
    x, _ = nnls(A, obs); resid = np.abs(A @ x - obs).max()
    nlink = b.get("C", 0) / rep.get("C", 1)                       # linkers per metal in the reference (all its C in that linker)
    res.append(dict(entry=r.entry, status="confirmed" if resid <= 0.05 and x.sum() > 0.02 else ("no change in cell" if np.abs(obs).max() < 0.02 else "NOT confirmed"),
                    resid=round(resid, 3), share=round(x.sum() / nlink, 2) if nlink else np.nan,
                    obs=" ".join(f"{e_}{v:+.2f}" for e_, v in zip(els, obs) if abs(v) > 0.01)))
R = pd.DataFrame(res); D = D.merge(R, on="entry", how="left")
out = [f"clean SI Fig 3: {len(D)} variants; cell-mass test: {D.status.value_counts().to_dict()}"]
out.append("by framework (confirmed / all): " + "; ".join(f"{f_} {int((g.status == 'confirmed').sum())}/{len(g)}" for f_, g in D.groupby("fwn")))
ROWS = ["fused benzo", "ethyl", "carboxylic acid", "methoxy", "methyl", "hydroxy", "formyl", "amino", "fused cyclobutyl (IRMOF-6)", "nitro", "cyano", "chloro", "fluoro", "iodo", "bromo", "sulfonic acid"]
out += ["", "| group | n | median | confirmed | median confirmed only | not confirmed | no cell/SMILES | no change in cell |", "|---|---|---|---|---|---|---|---|"]
for t in ROWS:
    g = D[D.type == t]
    if not len(g): continue
    cf = g[g.status == "confirmed"]
    out.append(f"| {t} | {len(g)} | {g.ratio.median():.2f} | {len(cf)} | {cf.ratio.median():.2f} | {int((g.status == 'NOT confirmed').sum())} | {int((g.status == 'no cell or SMILES').sum())} | {int((g.status == 'no change in cell').sum())} |")
for t in ("fused benzo", "ethyl", "carboxylic acid", "methoxy", "fused cyclobutyl (IRMOF-6)"):
    g = D[D.type == t]
    out += ["", f"## {t}: {len(g)}, Df {g.df_candidate.min():.1f}-{g.df_candidate.max():.1f} A (reference {g.df_anchor.min():.1f}-{g.df_anchor.max():.1f})"]
    for (f_, s_), h in g.groupby(["fwn", "source"]):
        lk = h.by.astype(str).map(lambda b: " + ".join(CalcMolFormula(Chem.MolFromSmiles(x.replace("[O-]", "O"))) if Chem.MolFromSmiles(x.replace("[O-]", "O")) else "unsanitisable" for x in b.split("; "))).value_counts().to_dict()
        out.append(f"- {f_} / {s_}: n {len(h)}, median {h.ratio.median():.2f} ({h.ratio.min():.2f}-{h.ratio.max():.2f}); status {h.status.value_counts().to_dict()}; new linkers {lk}; "
                   f"share of linkers replaced (confirmed) {sorted(h[h.status == 'confirmed'].share.round(2).unique().tolist())}")
    bad = g[g.status == "NOT confirmed"]
    if len(bad):
        out.append("  not confirmed: " + "; ".join(f"{e} (obs {o}, resid {rr})" for e, o, rr in zip(bad.entry, bad.obs, bad.resid)))
D[["entry", "source", "fwn", "type", "ratio", "status", "resid", "share", "obs"]].to_csv(H / "mass_bulk.csv", index=False)
(H / "mass_bulk.out").write_text("\n".join(out) + "\n", encoding="utf-8"); print("\n".join(out))
