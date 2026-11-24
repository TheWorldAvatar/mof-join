"""out_median/: the release chain's tables with ONE record per made framework: the framework's
ARC-MOF record whose simulated post-combustion uptake is the median of its records (nearest to the median when the count is
even). That record is both the C3 reference (for ARC-MOF variants) and the single origin of every distance and rank
(block-weighted space, built as in realised_hyp/recommend.py). nearest_k.csv is rebuilt from the same origin.
Writes out_median/ and need_csd.csv (near C3 candidates without a CSD search yet). Counts on screen."""
import re, shutil
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.preprocessing import StandardScaler
HERE = Path(__file__).resolve().parent; L = HERE.parents[3]
S, D = HERE / "out_highest", HERE / "out_median"
REL = L / "results/inputs_release_20261118"
if D.exists(): shutil.rmtree(D)
shutil.copytree(S, D, ignore=shutil.ignore_patterns("candidates.csv", "nearest_k.csv"))
M = pd.read_csv(REL / "_extra/mofid_entries.csv", usecols=["source", "native_key", "framework_id", "refcode", "topology", "nodes", "linkers"],
                dtype=str, keep_default_na=False)
fw_of_ref = M[M.refcode != ""].groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
arcM = M[M.source == "arc"].set_index("native_key")
arc = pd.read_csv(REL / "arc_mof_exp_final.csv", usecols=["Name", "Df", "post_combustion_vsa_mmol_g_uptake"], low_memory=False)
arc = arc.drop_duplicates("Name").set_index("Name")
c = pd.read_csv(HERE / "out/candidates.csv", low_memory=False)            # as coded (generator-matched), then rewritten here
c["_fw"] = c.refcode.astype(str).str.upper().map(fw_of_ref)
# ---- descriptor space (recommend.py's build, block weighting)
Dd = L.parent / "mof-descriptors/data/full"
nms = np.array([l.strip() for l in open(Dd / "racs_names.txt")]); cols = [l.strip() for l in open(Dd / "racs_columns.txt")]
keep = [i for i, cc in enumerate(cols) if re.match(r"^(f|mc|D_mc|lc|D_lc|func|D_func)-", cc)]
Xr = np.nan_to_num(np.load(Dd / "racs.npy", mmap_mode="r")[:, keep].astype(np.float32))
gcols = ["Density", "gASA", "vASA", "AVAf", "POAVAf", "Di", "Df", "Dif"]
Gm = pd.read_csv(Dd / "geometry.csv.gz", low_memory=False).drop_duplicates("entry").set_index("entry")
Xg = Gm.reindex(nms)[gcols].to_numpy(np.float32)
ok = np.isfinite(Xg).all(1) & pd.Index(nms).isin(arc.index)
nms, Xr, Xg = nms[ok], Xr[ok], Xg[ok]; Xr = Xr[:, Xr.std(0) > 0]
zs = lambda X: StandardScaler().fit_transform(X).astype(np.float32); blk = lambda X: X / np.sqrt(X.shape[1])
X = np.hstack([blk(zs(Xr)), blk(zs(Xg))]); del Xr
sq = (X * X).sum(1); idx = {n: i for i, n in enumerate(nms)}
# ---- one origin per framework: the median record
origin, med = {}, {}
for f_ in c._fw.dropna().unique():
    ents = M[(M.framework_id == f_) & (M.source == "arc")].native_key
    r = arc.loc[arc.index.intersection(ents)].dropna(subset=["post_combustion_vsa_mmol_g_uptake"])
    r = r[r.index.isin(idx)]
    if not len(r): continue
    u = r.post_combustion_vsa_mmol_g_uptake; m_ = float(u.median())
    o = (u - m_).abs().sort_values(kind="stable").index[0]
    origin[f_], med[f_] = o, float(u.loc[o])
print(f"frameworks with an origin record: {len(origin)} of {c._fw.nunique()}")
c["rank_block"] = np.nan; c["dist_block"] = np.nan; c["cutk_block"] = np.nan; c["ref_record"] = None
near_rows = []
K = 100
for f_, o in origin.items():
    q = X[idx[o]]; d2 = np.maximum((q * q).sum() + sq - 2 * (X @ q), 0); d2[idx[o]] = np.inf
    order = np.argsort(d2); rk = np.empty(len(d2), int); rk[order] = np.arange(1, len(d2) + 1); cut = float(np.sqrt(d2[order[K - 1]]))
    sel = (c._fw == f_) & c.source.astype(str).str.startswith("ARC")
    j = c.loc[sel, "entry"].map(idx)
    has = j.notna()
    ii = c.loc[sel].index[has.to_numpy()]; jj = j[has].astype(int).to_numpy()
    c.loc[ii, "rank_block"] = rk[jj]; c.loc[ii, "dist_block"] = np.sqrt(d2[jj]); c.loc[ii, "cutk_block"] = cut
    c.loc[c._fw == f_, "ref_record"] = o
    # k nearest of any chemistry from the origin (nearest_k.csv schema)
    anc_nn = set(zip(M[M.framework_id == f_].nodes, M[M.framework_id == f_].topology.str.split(",").str[0], M[M.framework_id == f_].linkers))
    var = set(c.loc[c._fw == f_, "entry"])
    for refc in c.loc[c._fw == f_, "refcode"].unique():
        for r_, jx in enumerate(order[:K]):
            n = nms[jx]; e = arcM.loc[n] if n in arcM.index else None
            nnn = (e.nodes, e.topology.split(",")[0], e.linkers) if e is not None else None
            u = arc.loc[n, "post_combustion_vsa_mmol_g_uptake"] if n in arc.index else np.nan
            dfv = arc.loc[n, "Df"] if n in arc.index else np.nan
            near_rows.append(dict(refcode=refc, ref_record=o, neighbour=n, rank=r_ + 1, dist_block=float(np.sqrt(d2[jx])),
                                  linker_variant=n in var, same_chemistry=bool(nnn in anc_nn) if nnn else False,
                                  experimental=n.startswith(("DB12-", "DB14-")), csd_refcode="", co2_uptake=u, df=dfv,
                                  pores_open=bool(dfv >= 3.3) if pd.notna(dfv) else None, anchor_co2_uptake=med[f_],
                                  ratio=u / med[f_] if med[f_] else np.nan))
# red triangles: every other record of the made framework that has descriptors, at its own distance from the origin
fwents = {f_: set(M[(M.framework_id == f_) & (M.source == "arc")].native_key) & set(idx) for f_ in origin}
extra = []
for row in list(near_rows):
    pass
nk = pd.DataFrame(near_rows)
nk["same_chemistry"] = [n in fwents.get(fw_of_ref.get(str(r).upper()), set()) for n, r in zip(nk.neighbour, nk.refcode)]
for f_, o in origin.items():
    q = X[idx[o]]; d2 = np.maximum((q * q).sum() + sq - 2 * (X @ q), 0); d2[idx[o]] = np.inf
    rk_ = d2.argsort().argsort() + 1
    for refc in c.loc[c._fw == f_, "refcode"].unique():
        have = set(nk.neighbour[nk.refcode == refc])
        for n in sorted(fwents[f_] - have - {o}):
            u = arc.loc[n, "post_combustion_vsa_mmol_g_uptake"]; dfv = arc.loc[n, "Df"]
            extra.append(dict(refcode=refc, ref_record=o, neighbour=n, rank=int(rk_[idx[n]]), dist_block=float(np.sqrt(d2[idx[n]])),
                              linker_variant=False, same_chemistry=True, experimental=n.startswith(("DB12-", "DB14-")), csd_refcode="",
                              co2_uptake=u, df=dfv, pores_open=bool(dfv >= 3.3), anchor_co2_uptake=med[f_], ratio=u / med[f_]))
near_rows = pd.concat([nk, pd.DataFrame(extra)], ignore_index=True).to_dict("records")
mil_ = fw_of_ref.get("WIDQEG")
print(f"MIL-47(V) framework records with descriptors (red triangles): {len(fwents[mil_]) - 1} besides the origin")
arcrow = c.co2_method.astype(str).str.startswith("ARC") & c._fw.isin(list(med))
c.loc[arcrow, "co2_anchor"] = c.loc[arcrow, "_fw"].map(med)
c["C2_near"] = np.where(c.rank_block.notna(), c.rank_block <= K, None)
po = c.pores_open.astype(str).str.upper().eq("TRUE")
up = (c.co2_candidate >= 1.5 * c.co2_anchor) & (c.co2_candidate >= c.co2_anchor + 0.5)
# M4 "every parent" (yes): the uptake test must also hold against the median record of every other made framework
# (among the matched anchors) that has the candidate's node and single-node net by release MOFid
E_ = pd.read_csv(S / "anchors_evidence.csv"); anc_fw = {fw_of_ref.get(r.upper()) for r in E_.refcode} & set(med)
fw_nn = {f_: set(zip(M[M.framework_id == f_].nodes, M[M.framework_id == f_].topology.str.split(",").str[0])) - {("", "")} for f_ in anc_fw}
ent_nn = {k: (v.nodes, v.topology.split(",")[0]) for k, v in arcM.iterrows()}
other_ok = []
for e, f_, q in zip(c.entry, c._fw, c.co2_candidate):
    nn_ = ent_nn.get(e); okk = True
    if nn_ and nn_[0] and nn_[1]:
        for g_ in anc_fw:
            if g_ != f_ and nn_ in fw_nn[g_]:
                rf = med[g_]
                if not (q >= 1.5 * rf and q >= rf + 0.5): okk = False; break
    other_ok.append(okk)
c["beats_all_parents"] = other_ok
c["C3_uptake_only_own"], c["C3_own"] = up, up & po                # option NO, kept for the text
c["C3_uptake_only"], c["C3"] = up & c.beats_all_parents, up & po & c.beats_all_parents
print(f"C3 rows: own framework only {int((up & po).sum()):,}; also beating every other parent {int(c.C3.sum()):,}")
need = c[(c.C3 | c.C3_own) & (c.C2_near == True) & pd.to_numeric(c.csd_hits, errors="coerce").isna()]
need.drop(columns="_fw").to_csv(HERE / "need_csd.csv", index=False)
print(f"near C3 candidates without a CSD search: {need.entry.nunique()} ({need.groupby(['metals', 'csd_linker']).ngroups} searches)")
c.drop(columns="_fw").to_csv(D / "candidates.csv", index=False)
pd.DataFrame(near_rows).to_csv(D / "nearest_k.csv", index=False)
mil = fw_of_ref.get("WIDQEG")
print(f"MIL-47(V): origin {origin[mil].split('-')[0]} record, uptake {med[mil]:.2f}")
print("done")
