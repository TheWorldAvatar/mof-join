"""text_numbers_median.md for rule P2 (median record per framework, one origin per framework, C3 also against every measured
made framework with the same node and single-node net). Counts, release names, hypothetical entry names and ARC-MOF/NIST
values only. Run with the mof-descriptors venv (RDKit, scikit-learn)."""
import re
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.preprocessing import StandardScaler
G = Path(__file__).resolve().parent; F = G.parent; L = F.parents[3]
O = F / "out_median_p2"; REL = L / "results/inputs_release_20261118"
M = pd.read_csv(REL / "_extra/mofid_entries.csv", usecols=["source", "native_key", "framework_id", "refcode", "topology", "nodes", "linkers"], dtype=str, keep_default_na=False)
fw_of_ref = M[M.refcode != ""].groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
arc = pd.read_csv(REL / "arc_mof_exp_final.csv", usecols=["Name", "Df", "post_combustion_vsa_mmol_g_uptake"], low_memory=False).drop_duplicates("Name").set_index("Name")
E = pd.read_csv(O / "anchors_evidence.csv"); E["fw"] = E.refcode.str.upper().map(fw_of_ref); c1 = set(E.refcode[E.C1 == True])
def names(f_):
    return sorted({x.strip() for v in E[E.fw == f_].names.dropna() for x in str(v).split(";") if x.strip() and "[" not in x})
NM = {fw_of_ref["WIDQEG"]: "MIL-47(V)", fw_of_ref["DOYBEA"]: "aluminium fumarate (MIL-53(Al)-FA)"}
nm = lambda f_: NM.get(f_) or (names(f_)[0] if names(f_) else f"unnamed framework {str(f_)[-4:]}")
c = pd.read_csv(O / "candidates.csv", low_memory=False, dtype={"removed_by_measured_relative": str})
for k in ("C2_near", "C3", "C3_own", "C3_uptake_only", "C3_uptake_only_own", "pores_open"):
    c[k] = c[k].astype(str).str.upper().eq("TRUE")
c["fw"] = c.refcode.astype(str).str.upper().map(fw_of_ref)
k = c[c.refcode.isin(c1)]
cs = pd.to_numeric(k.csd_hits, errors="coerce")
nb = (G / "fig6_numbers.md").read_text(encoding="utf-8")
LN = {"O=C([O-])c1ccc(C(=O)[O-])c2c1CC2": "cyclobutyl-fused BDC", "O=C([O-])c1ccc2cc(C(=O)[O-])ccc2c1": "2,6-NDC",
      "CCCc1cc2cc(C(=O)[O-])ccc2cc1C(=O)[O-]": "3-propyl-2,6-NDC", "O=C([O-])c1ccc(C(=O)[O-])c2ccccc12": "1,4-NDC",
      "O=C([O-])c1ccc(c2ccc(C(=O)[O-])cc2)cc1": "BPDC", "Cc1cc(C(=O)[O-])ccc1C(=O)[O-]": "methyl-BDC",
      "Cc1cc(C(=O)[O-])c(C)cc1C(=O)[O-]": "2,5-dimethyl-BDC", "O=C([O-])c1cc(O)c(C(=O)[O-])cc1O": "2,5-dihydroxy-BDC",
      "O=C([O-])c1ccc(C(=O)[O-])s1": "thiophene-2,5-DC", "O=C([O-])C12CCC(C(=O)[O-])(CC1)CC2": "bicyclo[2.2.2]octane-1,4-DC",
      "Cc1cc(C(=O)[O-])c2c(c1C(=O)[O-])CC2": "methyl-cyclobutyl-fused BDC", "O=C([O-])c1ccc(C(=O)[O-])c(O)c1": "hydroxy-BDC",
      "O=C([O-])c1c(O)c(O)c(C(=O)[O-])c2c1CC2": "dihydroxy-cyclobutyl-fused BDC", "O=C([O-])c1ccc(C(=O)[O-])c(C(=O)O)c1": "carboxy-BDC",
      "O=C([O-])c1c(Cl)c(Cl)c(C(=O)[O-])c2ccccc12": "dichloro-1,4-NDC"}
lname = lambda by: " + ".join(LN.get(s, s) for s in str(by).split("; "))
out = ["# Numbers for the text: release Figure 6, rule P2", "",
       "Rule: one reference record per made framework and database = the ARC-MOF record with the median simulated post-combustion "
       "CO2 uptake of the framework's records (mmol/g); distances and ranks from that same record (block-weighted descriptor space, "
       "268,684 ARC-MOF structures); clearly higher = >= 1.5 x and >= +0.5 mmol/g over the own reference AND over the reference of "
       "every other made framework that meets C1 and has the same node and single-node net (release MOFid); pores open = largest free "
       "sphere >= 3.3 A; near = rank <= 100; C4 = no CSD hit for the metal with every new linker.", ""]
# ---- funnel
rows = re.findall(r"^\| ([^|]+?) \| ([\d,]+) \| ([\d,]*) \|", nb, flags=re.M)
out += ["## Funnel (panel a): in the figure (structures or frameworks) / entries", ""] + [f"- {a}: {b} / {c_ or '-'}" for a, b, c_ in rows]
own_up = k[k.C3_uptake_only_own].entry.nunique(); own_po = k[k.C3_own].entry.nunique()
own_near = k[k.C3_own & k.C2_near]; own_fin = own_near[cs.loc[own_near.index] == 0]
out += ["", "Row that carries the relatives test: 'clearly higher uptake' (and every row below it).",
        f"- without the relatives test (own framework only): clearly higher {own_up:,} | pores open {own_po:,} | among the 100 nearest "
        f"{own_near.entry.nunique()} | not in the CSD {own_fin.entry.nunique()} (structures)",
        f"- with it (as drawn): clearly higher {k[k.C3_uptake_only].entry.nunique():,} | pores open {k[k.C3].entry.nunique():,} | among the 100 "
        f"nearest {k[k.C3 & k.C2_near].entry.nunique()} | not in the CSD {k[k.C3 & k.C2_near & (cs == 0)].entry.nunique()}", ""]
# ---- references
out += ["## Reference records (median) of the measured made frameworks", ""]
for f_ in sorted(set(k.fw.dropna()), key=nm):
    u = arc.loc[arc.index.intersection(M[(M.framework_id == f_) & (M.source == "arc")].native_key)].post_combustion_vsa_mmol_g_uptake.dropna()
    ref = sorted(k[k.fw == f_].co2_anchor.dropna().round(2).unique().tolist())
    out.append(f"- {nm(f_)}: {len(u)} ARC-MOF records, {u.min():.2f}-{u.max():.2f} mmol/g, reference (median record) {ref}")
# ---- alternative scalings from the single origin
Dd = L.parent / "mof-descriptors/data/full"
nms = np.array([l.strip() for l in open(Dd / "racs_names.txt")]); cols = [l.strip() for l in open(Dd / "racs_columns.txt")]
keep = [i for i, cc in enumerate(cols) if re.match(r"^(f|mc|D_mc|lc|D_lc|func|D_func)-", cc)]
Xr = np.nan_to_num(np.load(Dd / "racs.npy", mmap_mode="r")[:, keep].astype(np.float32))
gcols = ["Density", "gASA", "vASA", "AVAf", "POAVAf", "Di", "Df", "Dif"]
Gm = pd.read_csv(Dd / "geometry.csv.gz", low_memory=False).drop_duplicates("entry").set_index("entry")
Xg = Gm.reindex(nms)[gcols].to_numpy(np.float32)
okk = np.isfinite(Xg).all(1) & pd.Index(nms).isin(arc.index)
nms, Xr, Xg = nms[okk], Xr[okk], Xg[okk]; Xr = Xr[:, Xr.std(0) > 0]
zs = lambda X: StandardScaler().fit_transform(X).astype(np.float32); blk = lambda X: X / np.sqrt(X.shape[1])
rk = lambda X: ((pd.DataFrame(X).rank(pct=True).to_numpy() - 0.5) * np.sqrt(12)).astype(np.float32)
SP = {"block": np.hstack([blk(zs(Xr)), blk(zs(Xg))]), "plain": np.hstack([zs(Xr), zs(Xg)]), "rank": np.hstack([blk(rk(Xr)), blk(rk(Xg))])}
del Xr
idx = {n: i for i, n in enumerate(nms)}
def ranks(space, r_):
    X = SP[space]; q = X[idx[r_]]; d2 = np.maximum((q * q).sum() + (X * X).sum(1) - 2 * (X @ q), 0); d2[idx[r_]] = np.inf
    return d2.argsort().argsort() + 1
fin = k[k.C3 & k.C2_near & (cs == 0)].drop_duplicates("entry")
out += ["", f"## The {len(fin)} final variants", "",
        "| framework | entry | new linker(s) | all/part | uptake (mmol/g) | ratio to reference | rank (block) | Df (A) | within 100: unweighted | within 100: percentile-rank | within 100 from k of n framework records |",
        "|---|---|---|---|---:|---:|---:|---:|---|---|---|"]
RK = {}
for f_ in set(fin.fw):
    o = k[k.fw == f_].ref_record.dropna().iloc[0]
    RK[f_] = {s: ranks(s, o) for s in ("plain", "rank")}
    recs = [n for n in M[(M.framework_id == f_) & (M.source == "arc")].native_key if n in idx and pd.notna(arc.post_combustion_vsa_mmol_g_uptake.get(n))]
    RK[f_]["recs"] = {n: ranks("block", n) for n in recs}
for r in fin.sort_values(["fw", "co2_candidate"]).itertuples():
    j = idx.get(r.entry)
    pl = RK[r.fw]["plain"][j] <= 100 if j is not None else None; pr = RK[r.fw]["rank"][j] <= 100 if j is not None else None
    kk = sum(1 for v in RK[r.fw]["recs"].values() if j is not None and v[j] <= 100)
    out.append(f"| {nm(r.fw)} | {r.entry} | {lname(r.by)} | {r.replacement} | {r.co2_candidate:.2f} | {r.co2_candidate / r.co2_anchor:.2f} | "
               f"{int(r.rank_block)} | {r.df_candidate:.2f} | {'yes' if pl else 'no'} | {'yes' if pr else 'no'} | {kk} of {len(RK[r.fw]['recs'])} |")
# ---- near but in the CSD (fail only C4)
hit = k[k.C3 & k.C2_near & (cs > 0)].drop_duplicates("entry")
out += ["", f"## Near and clearly higher but in the CSD (fail only C4): {len(hit)}",
        "", *[f"- {nm(r.fw)}: {r.entry} | {lname(r.by)} | {r.co2_candidate:.2f} mmol/g | rank {int(r.rank_block)}" for r in hit.itertuples()]]
# ---- removed by the relatives test
rel = k[k.C3_uptake_only_own & (k.removed_by_measured_relative.fillna("") != "")]
out += ["", f"## Removed by the relatives test (clearly higher than their own framework, not than a measured relative): {rel.entry.nunique()} variants", ""]
for (a, b), g in rel.groupby([rel.fw.map(nm), rel.removed_by_measured_relative.map(lambda x: nm(x) if x else "")]):
    nr = g[g.C2_near & g.pores_open]; ncs = pd.to_numeric(nr.csd_hits, errors="coerce")
    out.append(f"- own framework {a}, removed by {b}: {g.entry.nunique()} (of these near with open pores {nr.entry.nunique()}, not in the CSD {int((ncs == 0).sum())})")
al = k[(k.fw == fw_of_ref["DOYBEA"]) & k.C3_own & k.C2_near].drop_duplicates("entry")
out += [f"- aluminium fumarate: {len(al)} near variants pass against aluminium fumarate (reference {al.co2_anchor.iloc[0]:.2f}) and fail against "
        f"MIL-53(Al) (reference 4.98): uptake {al.co2_candidate.min():.2f}-{al.co2_candidate.max():.2f} mmol/g, ratio "
        f"{(al.co2_candidate / al.co2_anchor).min():.2f}-{(al.co2_candidate / al.co2_anchor).max():.2f} to its own and "
        f"{(al.co2_candidate / 4.98).min():.2f}-{(al.co2_candidate / 4.98).max():.2f} to MIL-53(Al)"] if len(al) else []
# ---- pore test
pt = k[k.C3_uptake_only & ~k.pores_open]
ptn = pt[pt.C2_near]; ptf = ptn[pd.to_numeric(ptn.csd_hits, errors="coerce") == 0]
out += ["", f"## Pore test: removes {pt.entry.nunique():,} clearly higher variants ({pt.drop_duplicates('entry').fw.map(nm).value_counts().to_dict()}); "
        f"among the 100 nearest {ptn.entry.nunique()}, of which searched and not in the CSD {ptf.entry.nunique()} (would otherwise be final); "
        f"(closed-pore near variants are not searched: they fail C3 before C4; {int(pd.to_numeric(ptn.csd_hits, errors='coerce').isna().sum())} of {ptn.entry.nunique()})"]
# ---- panel c and other sections from the numbers file
out += ["", "## Panel c (MIL-47(V)), from fig6_numbers.md", ""] + [l for l in nb[nb.find("## (d)"):].splitlines()[:6] if l.strip()]
own = re.search(r"plotted in \(d\) as red triangles.*", nb)
out += [f"- {own.group(0)}" if own else ""]
out += ["", "## Added groups (SI Figure 3), from fig6_numbers.md", ""] + nb[nb.find("## (c)"):nb.find("Per anchor")].strip().splitlines()
out += ["", "## Kind of linker change and CSD check, from fig6_numbers.md", ""] + nb[nb.find("## Kind of linker change"):nb.find("## (d)")].strip().splitlines()
K = pd.read_csv(O / "functionalisation/kinds.csv", usecols=["refcode", "entry", "kind"])
x = k.merge(K, on=["refcode", "entry"], how="left"); x = x[x.C3 & ~x.by.astype(str).str.contains(";")]
dec = x.kind.isin(["substituents on same linker", "ring fused onto same linker"])
out += ["", "## Single new linker, meeting C3 (measured frameworks)", ""]
for lab, g in (("functionalised", x[dec]), ("replaced", x[~dec])):
    g = g.drop_duplicates("entry")
    out.append(f"- {lab}: {len(g)} variants, median ratio {np.nanmedian(g.co2_candidate / g.co2_anchor):.2f}, median block rank {np.nanmedian(g.rank_block):,.0f}")
rl = (G / "rules2.out").read_text(encoding="utf-8") if (G / "rules2.out").exists() else ""
out += ["", "## Relatives (other rules, same tables)", "", *[l for l in rl.splitlines() if l.startswith("P")][:5]]
out += ["", "## CSD searches", "",
        "- earlier chain cache reused; near set of the release run: 25 searches, 2 with hits (out_near/)",
        "- new near candidates of the median rule: 7 searches attempted at once (the CSD Python API exited after 514 s, none recorded); "
        "the 2 that belong to measured frameworks re-run: 2 searches, 0 hits (csd_median2/); the other 5 belong to a framework without "
        "C1 and never reach the funnel",
        f"- near candidates (P2) left unsearched: {int(pd.to_numeric(k[k.C3 & k.C2_near].csd_hits, errors='coerce').isna().sum())}"]
(G / "text_numbers_median.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print("\n".join(out[:60]))
