"""Realised hypotheticals: hypothetical records tied to an experimental CSD refcode, and their neighbourhoods.

Question: over the exported tables, how many hypothetical structures also have a refcode
(were made), what is their neighbourhood, and are there other interesting structures there for stability or uptake?


Part 1, ties. Every hypothetical record (identity = source + entry) gets its strongest tie to an experimental record
that carries a CSD refcode, on this ladder:
  exact copy      matched by same_framework.py at tight tolerances with normalised RMS <= 0.002 (near
                  check). The only tie that makes the hypothetical and the refcode the same structure.
  version         matched at tight tolerances, RMS above 0.002: the same framework from a different calculation or
                  cleaning (re-optimised = a different structure). A family link, not the same structure.
  family          same nodes+linkers (MOFid v1) and same CrystalNets net (records.csv family_id). Same chemistry and net,
                  geometry not compared.
  MOFid           same full MOFid string (nodes, linkers, MOFid net, catenation); records whose MOFid net did not
                  resolve are left out. MOFid nets often differ from CrystalNets, so this tier overlaps 'family' only partly.
Near-identical candidates that failed the structure match are counted as 'candidate, not matched' and are not ties.
Experimental records whose name is not a refcode (CoRE MOF 2019 entries named after a paper) are counted on their own:
they are hypothetical structures inside an experimental collection, not realisations.

Part 2, neighbourhoods (anchors = the structure-matched pairs only; --with-family adds node+linker+net
ties). Each realised hypothetical with an exact-copy or version tie is placed in the ARC-MOF descriptor
space (its own ARC-MOF record if it has one, otherwise the ARC-MOF DB12/DB14 record of its refcode). Family ties are
placed the same way as a second, looser set. Candidate neighbours = the 279,019 rows of the ARC-MOF database (frozen
arc_mof_exp_final.csv), hypothetical and experimental, minus the anchor's own records.
Neighbours depend on the descriptors and their scaling, so three choices are run on the same 156 descriptors
(RACs f, mc, D_mc, lc, D_lc, func, D_func + Zeo++ Density, gASA, vASA, AVAf, POAVAf, Di, Df, Dif):
  block    each column z-scored, each block (RACs, geometry) weighs the same: the Figure 3 map's input
  plain    each column z-scored, no block weights (RACs dominate by number of columns)
  rank     each column turned into its rank (quantile), then block weights (insensitive to outliers and units)
plus 'geometry' (the 8 pore columns only) as a contrast that is reported but not used for the robust set.
A neighbour is robust when it is among the anchor's k nearest under all three choices (k = --k, default 50); the
summary also gives the share that survives two of three, and r90 (the 90th percentile hypothetical-to-nearest-
hypothetical distance in each space) as the distance yardstick.

Properties of the neighbours, kept apart by kind:
  simulated  ARC-MOF post-combustion CO2 uptake and working capacity (mmol/g), methane storage working capacity
  measured   WS24 water stability label (Burtch 1-4) and MOFSimplify assigned decomposition temperature (from TGA
             curves in papers), joined to experimental neighbours by refcode family
  predicted  CoRE MOF 2025 thermal stability and water stability (MOFSimplify-type model output on the all-solvent-
             removed version), same join. Never read as measured.
Hypothetical neighbours have simulated properties only.

Run from the top folder (data/full holds the RACs and Zeo++ geometry of the ARC-MOF download):
  python3 realised_hyp/realised_hyp.py --stack . --data /path/to/data/full

Reads (under --stack): results/inputs_2026-10-27 (frozen tables: arc_mof_exp_final.csv, labels_WS24s_edited.csv,
full_TSD_data_edited.csv, CR_CoRE_MOF_2025_merged_output2.csv), results/identity/records.csv,
results/identity/near_check/pairs_NNN_checked.csv, results/repro/hyp_identity/records_export.csv (MOFid strings).
Writes <stack>/results/realised_hyp/: summary.md (aggregates and named public examples), ties.csv (every tied
hypothetical, strongest tie, partner), anchors.csv, neighbours_robust.csv, scheme_overlap.csv. Refcode-level files stay
on this machine.
"""
import argparse, glob, os, re, time
from pathlib import Path

import numpy as np, pandas as pd
from sklearn.preprocessing import StandardScaler

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--stack", default="../local-stack"); ap.add_argument("--data", default="data/full")
ap.add_argument("--csv-dir", default="", help="frozen tables (default <stack>/results/inputs_2026-10-27)")
ap.add_argument("--exact", type=float, default=0.002); ap.add_argument("--k", type=int, default=50)
ap.add_argument("--chunk", type=int, default=128); ap.add_argument("--max-family-anchors", type=int, default=3000)
ap.add_argument("--with-family", action="store_true",
                help="also use node+linker+net ties as anchors (default: only the structure-matched pairs)")
ap.add_argument("--out", default="", help="output folder (default <stack>/results/realised_hyp); a separate folder keeps a run on other tables apart")
ap.add_argument("--mofid", default="", help="MOFid strings in the records_export.csv shape (default <stack>/results/repro/hyp_identity/records_export.csv, the earlier graph; release_ext/release_inputs.py writes one from the release's MOFid runs)")
a = ap.parse_args()
S = Path(a.stack); B = Path(a.csv_dir) if a.csv_dir else S / "results" / "inputs_2026-10-27"
OUT = Path(a.out) if a.out else S / "results" / "realised_hyp"; OUT.mkdir(parents=True, exist_ok=True)
assert "Final_data_used" not in str(B), "use the exported tables, not the provider folder"
t0 = time.time(); log = lambda s: print(f"[{time.time() - t0:6.0f} s] {s}", flush=True); rng = np.random.default_rng(0)
REF = re.compile(r"^([A-Za-z]{6})([0-9]{2})?(?=_|$|\.)")
EXP_SOURCES = {"CoRE MOF 2019", "CoRE MOF 2025", "CSD MOF Collection"}
L = []  # summary lines


def is_exp(source, entry, flag=False):
    return source in EXP_SOURCES or (source.startswith("ARC") and entry.startswith(("DB12-", "DB14-"))) or bool(flag)


def refcode(source, entry):
    """Full refcode from an experimental entry name, '' when the name is not a refcode."""
    e = entry.split("-", 1)[1] if source.startswith("ARC") and "-" in entry else entry
    m = REF.match(e)
    return (m.group(1) + (m.group(2) or "")).upper() if m else ""


def label(source, entry):
    return f"{source} {entry.split('-')[0]}" if source.startswith("ARC") else source


# ---------------------------------------------------------------- part 1: ties
R = pd.read_csv(S / "results/identity/records.csv", dtype=str, keep_default_na=False)
R["exp"] = [is_exp(s, e, f == "True") for s, e, f in zip(R.source, R.entry, R.experimental)]
R["ref"] = [refcode(s, e) if x else "" for s, e, x in zip(R.source, R.entry, R.exp)]
hyp = R[~R.exp]
log(f"records.csv: {len(R):,} records, {len(hyp):,} hypothetical; experimental with a refcode name {(R.ref != '').sum():,}, "
    f"experimental without {(R.exp & (R.ref == '')).sum():,}")

rows = [r for f in sorted(glob.glob(str(S / "results/identity/near_check/pairs_[0-9][0-9][0-9]_checked.csv")))
        for r in pd.read_csv(f, dtype=str, keep_default_na=False).to_dict("records")]
expflag = dict(zip(zip(R.source, R.entry), R.exp))
ties, unmatched, paper_named = [], 0, set()
for r in rows:
    A, Bp = (r["source_a"], r["entry_a"]), (r["source_b"], r["entry_b"])
    ea, eb = expflag.get(A, is_exp(*A)), expflag.get(Bp, is_exp(*Bp))
    if ea == eb:
        continue
    h, x = (A, Bp) if eb else (Bp, A)
    rc = refcode(*x)
    if not rc:
        paper_named.add(h) if r.get("verdict") == "same" else None; continue
    rms = float(r["rms"]) if r.get("rms") else np.nan
    if r.get("verdict") != "same":
        unmatched += 1; continue
    ties.append(dict(source=h[0], entry=h[1], tie="exact copy" if rms <= a.exact else "version", rms=rms,
                     partner_source=x[0], partner_entry=x[1], refcode=rc))
log(f"near check: {len(rows):,} pairs; experimental+hypothetical matched {len(ties):,}, not matched {unmatched:,}")

# family: same nodes+linkers + CrystalNets net as an experimental record with a refcode
fam_exp = R[(R.ref != "") & (R.family_id != "")].groupby("family_id").ref.agg(lambda s: sorted(set(s)))
for s, e, f in zip(hyp.source, hyp.entry, hyp.family_id):
    if f and f in fam_exp.index:
        ties.append(dict(source=s, entry=e, tie="family", rms=np.nan, partner_source="", partner_entry="",
                         refcode=";".join(fam_exp[f][:5]) + (f";+{len(fam_exp[f]) - 5}" if len(fam_exp[f]) > 5 else "")))

# MOFid: full string, resolved net only
mp = Path(a.mofid) if a.mofid else S / "results/repro/hyp_identity/records_export.csv"
if mp.exists():
    M = pd.read_csv(mp, dtype=str, keep_default_na=False)
    M["entry"] = M.rec.str.rsplit("/", n=1).str[-1]
    M = M[(M.mofid != "") & ~M.mofid.str.contains(r"UNKNOWN|ERROR|NA\b|MISMATCH", regex=True)]
    Mx = M[(M.exp == "1") & (M.refkey != "")]
    mof_exp = Mx.groupby("mofid").refkey.nunique()
    Mh = M[(M.exp != "1") & M.mofid.isin(mof_exp.index)]
    for s, e, m in zip(Mh.source, Mh.entry, Mh.mofid):
        ties.append(dict(source=s, entry=e, tie="MOFid", rms=np.nan, partner_source="", partner_entry="",
                         refcode=f"{mof_exp[m]} refcode(s)"))
else:
    log(f"no {mp}: MOFid tier left out")

T = pd.DataFrame(ties)
order = {"exact copy": 0, "version": 1, "family": 2, "MOFid": 3}
T["rank"] = T.tie.map(order)
T = T.sort_values(["rank", "rms"]).drop_duplicates(["source", "entry"]).drop(columns="rank")
T.to_csv(OUT / "ties.csv", index=False)
T["lab"] = [label(s, e) for s, e in zip(T.source, T.entry)]
tab = T.pivot_table(index="lab", columns="tie", values="entry", aggfunc="count", fill_value=0)
tab = tab.reindex(columns=[c for c in order if c in tab.columns])
tot = hyp.assign(lab=[label(s, e) for s, e in zip(hyp.source, hyp.entry)]).groupby("lab").size()
L += ["# Realised hypotheticals and their neighbourhoods", "",
      f"Frozen tables: `{B}`. Hypothetical identity = source + entry. Each hypothetical counted once, at its strongest tie.", "",
      "## 1. How many hypotheticals tie to a refcode", "",
      "| source | hypothetical records | " + " | ".join(tab.columns) + " | any tie |", "|---|---:|" + "---:|" * (len(tab.columns) + 1)]
for lab_, r in tab.iterrows():
    L.append(f"| {lab_} | {tot.get(lab_, 0):,} | " + " | ".join(f"{int(v):,}" for v in r) + f" | {int(r.sum()):,} |")
L.append(f"| **all** | {len(hyp):,} | " + " | ".join(f"{int(tab[c].sum()):,}" for c in tab.columns) + f" | {len(T):,} |")
strong = T[T.tie.isin(["exact copy", "version"])]
nmatched = sum(1 for t in ties if t["tie"] in ("exact copy", "version"))
L += ["", f"- Same structure (exact copy, RMS <= {a.exact}): {(T.tie == 'exact copy').sum():,} hypothetical records.",
      f"- Same framework, different calculation (version): {(T.tie == 'version').sum():,} records, "
      f"{strong[strong.tie == 'version'].refcode.str[:6].nunique():,} refcode families; RMS median "
      f"{strong[strong.tie == 'version'].rms.median():.3f}.",
      f"- Structure-matched hypothetical-experimental pairs with a refcode on the experimental side: {nmatched:,}, "
      f"{len(strong):,} distinct hypotheticals, {strong.refcode.nunique():,} refcodes. Pairs whose experimental side is "
      f"a paper-named CoRE MOF 2019 entry are left out (below).",
      f"- Near-identical candidates that failed the structure match: {unmatched:,} pairs (not ties).",
      f"- Hypotheticals matched only to CoRE MOF 2019 entries named after a paper (no refcode): {len(paper_named):,}.",
      f"- Node+linker+net equivalent to a refcode (same nodes+linkers and CrystalNets net, whatever the stronger tie): "
      f"{hyp.family_id.isin(fam_exp.index).sum():,} hypothetical records, in {hyp.family_id[hyp.family_id.isin(fam_exp.index)].nunique():,} "
      f"families, matching {R[(R.ref != '') & (R.family_id != '') & R.family_id.isin(set(hyp.family_id))].ref.str[:6].nunique():,} refcode families. "
      f"Hypotheticals with a family label at all: {(hyp.family_id != '').sum():,}.",
      "- Family and MOFid ties say the chemistry and net exist in the CSD, not that this hypothetical was made."]
log("ties done")

# ---------------------------------------------------------------- part 2: neighbourhoods
arc = pd.read_csv(B / "arc_mof_exp_final.csv", low_memory=False)
props = {"co2_uptake": "post_combustion_vsa_mmol_g_uptake", "co2_wc": "post_combustion_vsa_mmol_g_working_capacity",
         "ch4_wc": "methane_storage_psa_v_v_working_capacity"}
props = {k: v for k, v in props.items() if v in arc.columns}
arc = arc.drop_duplicates("Name").set_index("Name")
names = np.array([l.strip() for l in open(f"{a.data}/racs_names.txt")]); cols = [l.strip() for l in open(f"{a.data}/racs_columns.txt")]
keep = [i for i, c in enumerate(cols) if re.match(r"^(f|mc|D_mc|lc|D_lc|func|D_func)-", c)]
Xr = np.nan_to_num(np.load(f"{a.data}/racs.npy", mmap_mode="r")[:, keep].astype(np.float32))
gcols = ["Density", "gASA", "vASA", "AVAf", "POAVAf", "Di", "Df", "Dif"]
G = pd.read_csv(f"{a.data}/geometry.csv.gz", low_memory=False).drop_duplicates("entry").set_index("entry")
Xg = G.reindex(names)[gcols].to_numpy(np.float32)
ok = np.isfinite(Xg).all(1) & pd.Index(names).isin(arc.index)     # the ARC-MOF database rows only
names, Xr, Xg = names[ok], Xr[ok], Xg[ok]; Xr = Xr[:, Xr.std(0) > 0]
if not ok.any():
    raise SystemExit("no RAC name matches an ARC-MOF table Name: check the name format in data/full/racs_names.txt")
log(f"descriptor space: {len(names):,} ARC-MOF database rows with RACs + geometry ({Xr.shape[1]} RAC columns); "
    f"table has {len(arc):,}")
idx = {n: i for i, n in enumerate(names)}
db = np.array([n.split("-", 1)[0] for n in names]); isexp = np.isin(db, ["DB12", "DB14"])
nref = np.array([refcode("ARC", n) if x else "" for n, x in zip(names, isexp)])


def zs(X):
    return StandardScaler().fit_transform(X).astype(np.float32)


def rk(X):
    return ((pd.DataFrame(X).rank(pct=True).to_numpy() - 0.5) * np.sqrt(12)).astype(np.float32)


blk = lambda X: X / np.sqrt(X.shape[1])
spaces = {"block": np.hstack([blk(zs(Xr)), blk(zs(Xg))]), "plain": np.hstack([zs(Xr), zs(Xg)]),
          "rank": np.hstack([blk(rk(Xr)), blk(rk(Xg))]), "geometry": zs(Xg)}
del Xr
log("four spaces built")

# anchors: own ARC record, else the ARC experimental record(s) of the refcode
by_ref = pd.Series(np.arange(len(names))[nref != ""]).groupby(nref[nref != ""]).agg(list).to_dict()
by_fam = pd.Series(np.arange(len(names))[nref != ""]).groupby(np.array([r[:6] for r in nref[nref != ""]])).agg(list).to_dict()
anc = []
for r in T.itertuples():
    if r.tie == "MOFid" or (r.tie == "family" and not a.with_family):
        continue
    own = idx.get(r.entry) if r.source.startswith("ARC") else None
    if own is not None:
        pos, how = [own], "own ARC-MOF record"
    elif r.tie in ("exact copy", "version"):
        pos = by_ref.get(r.refcode) or by_fam.get(r.refcode[:6]) or []; how = "refcode's ARC-MOF record"
    else:
        pos, how = [], ""
    if pos:
        anc.append(dict(source=r.source, entry=r.entry, tie=r.tie, refcode=r.refcode, placed=how, pos=pos))
A = pd.DataFrame(anc)
fam_anc = A[A.tie == "family"]
if len(fam_anc) > a.max_family_anchors:
    fam_anc = fam_anc.sample(a.max_family_anchors, random_state=0)
A = pd.concat([A[A.tie != "family"], fam_anc])
log(f"anchors placed: {len(A):,} ({A.tie.value_counts().to_dict()})")
if A.empty:
    raise SystemExit("no anchor could be placed in the ARC-MOF space")

hidx = np.flatnonzero(~isexp)
sqs = {s: (X * X).sum(1) for s, X in spaces.items()}
scale = {}
samp = rng.choice(hidx, min(4000, len(hidx)), replace=False)
for sname, X in spaces.items():
    XH, sqH, best = X[hidx], sqs[sname][hidx], []
    for c in range(0, len(samp), a.chunk):
        b = samp[c:c + a.chunk]
        d2 = np.maximum(sqs[sname][b, None] + sqH[None, :] - 2 * X[b] @ XH.T, 0)
        d2[b[:, None] == hidx[None, :]] = np.inf          # not its own neighbour
        best.append(np.sqrt(d2.min(1)))
    scale[sname] = float(np.percentile(np.concatenate(best), 90)); del XH
log(f"r90 per space: {scale}")


def knn(sname, rows, excl, k):
    X = spaces[sname]; q = X[rows].mean(0)     # several records of one refcode: their mean
    d2 = np.maximum((q * q).sum() + sqs[sname] - 2 * (X @ q), 0); d2[excl] = np.inf
    j = np.argpartition(d2, k)[:k]; j = j[np.argsort(d2[j])]
    return j, np.sqrt(d2[j])


nb_rows, overlap = [], []
for i, r in enumerate(A.itertuples()):
    excl = list(r.pos) + by_ref.get(r.refcode, [])
    res = {s: knn(s, r.pos, excl, a.k) for s in spaces}
    sets = {s: set(res[s][0]) for s in res}
    main = ["block", "plain", "rank"]
    votes = pd.Series([j for s in main for j in sets[s]]).value_counts()
    overlap.append(dict(anchor=r.entry, tie=r.tie, all3=int((votes == 3).sum()), two_of3=int((votes >= 2).sum()),
                        block_plain=len(sets["block"] & sets["plain"]), block_rank=len(sets["block"] & sets["rank"]),
                        block_geometry=len(sets["block"] & sets["geometry"]), k=a.k))
    dmap = {s: dict(zip(res[s][0], res[s][1] / scale[s])) for s in main}
    for j in votes.index[votes == 3]:
        nb_rows.append(dict(anchor_source=r.source, anchor_entry=r.entry, tie=r.tie, anchor_refcode=r.refcode,
                            neighbour=names[j], neighbour_experimental=bool(isexp[j]), neighbour_refcode=nref[j],
                            in_geometry_knn=j in sets["geometry"],
                            **{f"d_{s}_r90": round(float(dmap[s][j]), 3) for s in main}))
    if i % 200 == 0:
        log(f"  {i:,} / {len(A):,} anchors")
O = pd.DataFrame(overlap); N = pd.DataFrame(nb_rows)
O.to_csv(OUT / "scheme_overlap.csv", index=False)
A.assign(pos=[";".join(names[p] for p in x) for x in A.pos]).to_csv(OUT / "anchors.csv", index=False)

# properties
for k, c in props.items():
    v = pd.to_numeric(arc[c], errors="coerce")
    if len(N):
        N[k] = N.neighbour.map(v)
    A[k] = [np.nanmean(v.reindex(names[p]).to_numpy(float)) for p in A.pos]
if len(N):
    N = N.merge(A[["entry", *props]].rename(columns={"entry": "anchor_entry", **{k: f"anchor_{k}" for k in props}}),
                on="anchor_entry", how="left")
ws = pd.read_csv(B / "labels_WS24s_edited.csv", usecols=["refcode", "Burtch label"], dtype=str).dropna()
ws["fam"] = ws.refcode.str.strip().str.upper().str[:6]; ws["w"] = pd.to_numeric(ws["Burtch label"], errors="coerce")
td = pd.read_csv(B / "full_TSD_data_edited.csv", usecols=["refcode", "assigned_T_decomp (°C)"]).dropna()
td["fam"] = td.refcode.astype(str).str.upper().str[:6]
c25 = pd.read_csv(B / "CR_CoRE_MOF_2025_merged_output2.csv", low_memory=False,
                  usecols=["csd_refcode", "Extension", "Thermal_stability", "Water_stability"])
c25 = c25[c25.Extension.astype(str).str.contains("All Solvent", na=False)]
c25["fam"] = c25.csd_refcode.astype(str).str.upper().str[:6]
meas_w = ws.groupby("fam").w.median(); meas_t = td.groupby("fam")["assigned_T_decomp (°C)"].median()
pred_t = pd.to_numeric(c25.Thermal_stability, errors="coerce").groupby(c25.fam).median()
pred_w = pd.to_numeric(c25.Water_stability, errors="coerce").groupby(c25.fam).median()
if len(N):
    f = N.neighbour_refcode.str[:6]
    N["measured_water_label"] = f.map(meas_w); N["measured_Td_C"] = f.map(meas_t)
    N["predicted_Td_C_core2025"] = f.map(pred_t); N["predicted_water_core2025"] = f.map(pred_w)
    N.to_csv(OUT / "neighbours_robust.csv", index=False)

# ---------------------------------------------------------------- summary
L += ["", "## 2. Where the realised hypotheticals sit (ARC-MOF database space)", "",
      f"Anchors placed: {len(A):,} ({', '.join(f'{k} {v:,}' for k, v in A.tie.value_counts().items())}); "
      f"placed by their own ARC-MOF record {(A.placed == 'own ARC-MOF record').sum():,}, by the refcode's record "
      f"{(A.placed != 'own ARC-MOF record').sum():,}. Family anchors capped at {a.max_family_anchors:,} (random). "
      f"Distance yardstick r90 per space: " + ", ".join(f"{s} {v:.3f}" for s, v in scale.items()) + ".", "",
      f"How much the {a.k} nearest neighbours agree between descriptor choices (median over anchors):", "",
      "| tie | anchors | in all three | in two of three | block & plain | block & rank | block & geometry only |",
      "|---|---:|---:|---:|---:|---:|---:|"]
for t_, g in O.groupby("tie"):
    L.append(f"| {t_} | {len(g):,} | {g.all3.median():.0f} | {g.two_of3.median():.0f} | {g.block_plain.median():.0f} | "
             f"{g.block_rank.median():.0f} | {g.block_geometry.median():.0f} |")
if len(N):
    N["within_r90_all"] = (N[[f"d_{s}_r90" for s in ("block", "plain", "rank")]] <= 1).all(1)
    L += ["", "## 3. What the robust neighbours hold", "",
          f"Robust = among the {a.k} nearest in all three choices. {len(N):,} anchor-neighbour pairs, "
          f"{N.neighbour.nunique():,} distinct neighbours, {N.neighbour_experimental.mean():.0%} experimental; "
          f"{N.within_r90_all.mean():.0%} of pairs also within r90 in all three spaces.", ""]
    if "co2_uptake" in N:
        hi = np.nanpercentile(pd.to_numeric(arc[props["co2_uptake"]], errors="coerce"), 90)
        better = N[(N.co2_uptake >= 1.5 * N.anchor_co2_uptake) & (N.co2_uptake >= hi)]
        L += [f"- Simulated CO2 (post-combustion uptake, mmol/g): neighbour minus anchor, median "
              f"{(N.co2_uptake - N.anchor_co2_uptake).median():+.2f}; neighbours at least 1.5x their anchor and in the "
              f"ARC-MOF top 10% (>= {hi:.2f}): {len(better):,} pairs, {better.neighbour.nunique():,} distinct structures, "
              f"around {better.anchor_entry.nunique():,} anchors ({better.neighbour_experimental.sum():,} of the pairs experimental)."]
    e = N[N.neighbour_experimental]
    L += [f"- Measured stability on experimental neighbours: water label for {e.measured_water_label.notna().sum():,} pairs "
          f"(label 4 = most stable: {(e.measured_water_label == 4).sum():,}); measured decomposition temperature for "
          f"{e.measured_Td_C.notna().sum():,} (>= 400 C: {(e.measured_Td_C >= 400).sum():,}).",
          f"- Predicted stability (CoRE MOF 2025 model output, all solvent removed) on experimental neighbours: Td for "
          f"{e.predicted_Td_C_core2025.notna().sum():,} pairs (>= 400 C: {(e.predicted_Td_C_core2025 >= 400).sum():,}). "
          f"Model output, not a measurement.",
          "- Hypothetical neighbours carry simulated uptake only; no stability, measured or predicted.", "",
          "### Anchors with the most robust neighbours (public ARC-MOF names)", "",
          "| anchor | tie | robust neighbours | experimental among them | best neighbour CO2 uptake | anchor CO2 uptake |",
          "|---|---|---:|---:|---:|---:|"]
    g = N.groupby(["anchor_entry", "tie"]).size()
    strong_t = g[g.index.get_level_values(1) != "family"].sort_values(ascending=False).head(15)
    top = pd.concat([strong_t, g[g.index.get_level_values(1) == "family"].sort_values(ascending=False).head(10)])
    for (ae, t_), n in top.items():
        x = N[N.anchor_entry == ae]
        L.append(f"| {ae} | {t_} | {n} | {int(x.neighbour_experimental.sum())} | "
                 f"{x.co2_uptake.max() if 'co2_uptake' in x else float('nan'):.2f} | "
                 f"{x.anchor_co2_uptake.iloc[0] if 'anchor_co2_uptake' in x else float('nan'):.2f} |")
else:
    L += ["", "No neighbour survived all three descriptor choices."]
L += ["", "## Limits", "",
      "- Only ARC-MOF has RACs, so only anchors with an ARC-MOF record (own or refcode's) are placed; Boyd-Woo and "
      "QMOF hypotheticals appear through their refcode's ARC-MOF record.",
      "- Counts of neighbours reflect where the generators sampled densely, not chemical interest.",
      "- Simulated uptake (mixture, 298 K) and measured isotherms are different experiments; measured and predicted "
      "stability are kept in separate columns and never pooled.",
      "- Exploratory."]
(OUT / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("\n".join(L)); log(f"wrote {OUT}/summary.md, ties.csv, anchors.csv, neighbours_robust.csv, scheme_overlap.csv")
