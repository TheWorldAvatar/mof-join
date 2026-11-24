"""C1/C4: which variants have a linker SMILES (release MOFid) that RDKit reads with a radical atom or cannot
sanitise. Tests the new linker(s) of the variant (candidates.by) and every linker MOFid gives for the entry. Writes
radical_entries.csv (hypothetical entry names only) and the filtered tables out_si3_clean/ for the SI Fig 3 redraw. Counts only."""
import shutil
from pathlib import Path
import numpy as np, pandas as pd
from rdkit import Chem, RDLogger
RDLogger.DisableLog("rdApp.*")
H = Path(__file__).resolve().parent; F = H.parents[1]; L = F.parents[3]
O = F / "out_median_p2"; REL = L / "results/inputs_release_20261118"
M = pd.read_csv(REL / "_extra/mofid_entries.csv", usecols=["source", "native_key", "framework_id", "refcode", "linkers"], dtype=str, keep_default_na=False)
fw = M[M.refcode != ""].groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
E = pd.read_csv(O / "anchors_evidence.csv"); E["fw"] = E.refcode.str.upper().map(fw)
def names(f_): return sorted({x.strip() for v in E[E.fw == f_].names.dropna() for x in str(v).split(";") if x.strip() and "[" not in x})
def nm(f_): return {fw["WIDQEG"]: "MIL-47(V)", fw["DOYBEA"]: "Al fumarate"}.get(f_) or (names(f_)[0] if names(f_) else f"unnamed ({str(f_)[-4:]})")
SRC = {"ARC_MOF 2025": "arc", "Boyd-Woo": "boyd", "QMOF_2025": "qmof", "MOFx-DB Tobacco": "mofxdb"}
lk = M[M.source.isin(SRC.values())].drop_duplicates(["source", "native_key"]).set_index(["source", "native_key"]).linkers
cache = {}
def bad(smi):
    """'radical', 'unreadable' or '' for one SMILES."""
    if smi in cache: return cache[smi]
    m = Chem.MolFromSmiles(smi, sanitize=False)
    if m is None: r = "unreadable"
    else:
        try: Chem.SanitizeMol(m); r = "radical" if any(a.GetNumRadicalElectrons() for a in m.GetAtoms()) else ""
        except Exception: r = "unsanitisable"
    cache[smi] = r; return r
def worst(smis):
    fl = {bad(s) for s in smis if s}
    return "radical" if "radical" in fl else ("unsanitisable" if "unsanitisable" in fl else ("unreadable" if "unreadable" in fl else ""))
c = pd.read_csv(O / "candidates.csv", low_memory=False)
u = c.drop_duplicates(["source", "entry"])[["source", "entry", "by"]].copy()
u["by_flag"] = [worst(str(b).split("; ")) if isinstance(b, str) else "" for b in u.by]
u["mofid_flag"] = [worst(str(lk.get((SRC.get(s, ""), e), "")).split(".")) for s, e in zip(u.source, u.entry)]
u["flag"] = np.where(u.by_flag != "", u.by_flag, u.mofid_flag)
u[u.flag != ""][["source", "entry", "by_flag", "mofid_flag"]].to_csv(H / "radical_entries.csv", index=False)
fl = u.set_index(["source", "entry"]).flag
c["flag"] = [fl.get((s, e), "") for s, e in zip(c.source, c.entry)]
out = [f"variants (unique source+entry) in candidates: {len(u):,}; with a flagged linker: {int((u.flag != '').sum()):,} "
       f"({u.flag.value_counts().to_dict()}); flagged via the new linker {int((u.by_flag != '').sum()):,}, via the entry's MOFid linkers {int((u.mofid_flag != '').sum()):,}"]
# C4: funnel rows (C1 frameworks)
c["fw"] = c.refcode.astype(str).str.upper().map(fw)
for k_ in ("C2_near", "C3", "C3_uptake_only", "pores_open"):
    c[k_] = c[k_].astype(str).str.upper().eq("TRUE")
k = c[c.refcode.isin(set(E.refcode[E.C1 == True]))]
def cnt(s): s = s.drop_duplicates("entry"); return f"{len(s):,} of which flagged {int((s.flag != '').sum()):,}"
out.append(f"C4 funnel: linker replaced {cnt(k)}; clearly higher (relatives test) {cnt(k[k.C3_uptake_only])}; pores open {cnt(k[k.C3])}; "
           f"near {cnt(k[k.C3 & k.C2_near])}; finals {cnt(k[k.C3 & k.C2_near & (pd.to_numeric(k.csd_hits, errors='coerce') == 0)])}")
fl3 = k[k.C3 & k.C2_near & (k.flag != "")].drop_duplicates("entry")
out.append("  flagged among the near: " + "; ".join(f"{e} ({f})" for e, f in zip(fl3.entry, fl3.flag)) if len(fl3) else "  flagged among the near: none")
# C1: SI Fig 3 table
kk = pd.read_csv(O / "functionalisation/kinds.csv")
c = c.merge(kk[["refcode", "source", "entry", "kind", "type", "groups"]], on=["refcode", "source", "entry"], how="left")
comp = c.co2_candidate.notna() & c.co2_anchor.notna()
D = c[c.kind.isin(["substituents on same linker", "ring fused onto same linker"]) & comp & c.pores_open].copy()
D["ratio"] = D.co2_candidate / D.co2_anchor; D["fwn"] = D.fw.map(nm)
out.append(f"C1 SI Fig 3: {len(D)} variants; flagged {int((D.flag != '').sum())} ({D.flag[D.flag != ''].value_counts().to_dict()})")
g = D.groupby("type").agg(n=("entry", "size"), flagged=("flag", lambda s: int((s != "").sum())))
out.append("  by group (n / flagged): " + "; ".join(f"{t} {r.n}/{r.flagged}" for t, r in g.sort_values("n", ascending=False).iterrows() if r.n >= 4 or r.flagged))
g2 = D.groupby("fwn").agg(n=("entry", "size"), flagged=("flag", lambda s: int((s != "").sum())))
out.append("  by framework (n / flagged): " + "; ".join(f"{t} {r.n}/{r.flagged}" for t, r in g2.sort_values("n", ascending=False).iterrows()))
fam = D[D.entry.str.contains(r"^DB1-MIL47V-(?:ADC|irmof16|BTC)_B-irmof6_B_No", regex=True) & (D.type == "fused cyclobutyl (IRMOF-6)")]
out.append(f"  +C3H4-per-V family (DB1 MIL-47(V) two-token irmof6 entries labelled fused cyclobutyl): {len(fam)}, flagged by radical test {int((fam.flag != '').sum())}")
# filtered tables for the redraw: drop flagged variants
D_ = H / "out_si3_clean"; (D_ / "functionalisation").mkdir(parents=True, exist_ok=True)
for f_ in ("summary.md", "ties.csv", "anchors_evidence.csv", "nearest_k.csv", "anchor_records.csv", "functionalisation/kinds.csv"):
    shutil.copy2(O / f_, D_ / f_)
keep = set(u[u.flag != "radical"].entry)   # rule: radical linkers out; unsanitisable (valence notation) kept
raw = pd.read_csv(O / "candidates.csv", low_memory=False, dtype=str, keep_default_na=False)
raw[raw.entry.isin(keep)].to_csv(D_ / "candidates.csv", index=False)
out.append(f"out_si3_clean/candidates.csv: {raw.entry.isin(keep).sum():,} of {len(raw):,} rows kept")
(H / "radicals.out").write_text("\n".join(out) + "\n", encoding="utf-8"); print("\n".join(out))
g = D.groupby("type").agg(n=("entry", "size"), radical=("flag", lambda s: int((s == "radical").sum())), other=("flag", lambda s: int(s.isin(["unsanitisable", "unreadable"]).sum())))
x = ["  SI Fig 3 groups (n / radical / unsanitisable): " + "; ".join(f"{t} {r.n}/{r.radical}/{r.other}" for t, r in g.sort_values("n", ascending=False).iterrows() if r.n >= 4)]
g2 = D.groupby("fwn").agg(n=("entry", "size"), radical=("flag", lambda s: int((s == "radical").sum())), other=("flag", lambda s: int(s.isin(["unsanitisable", "unreadable"]).sum())))
x.append("  by framework (n / radical / unsanitisable): " + "; ".join(f"{t} {r.n}/{r.radical}/{r.other}" for t, r in g2.sort_values("n", ascending=False).iterrows()))
ex = D[D.flag == "unsanitisable"].by.astype(str).value_counts().head(5)
x.append("  most common unsanitisable new-linker SMILES in SI Fig 3: " + " | ".join(f"{s} ({n})" for s, n in ex.items()))
(H / "radicals.out").write_text((H / "radicals.out").read_text(encoding="utf-8") + "\n".join(x) + "\n", encoding="utf-8"); print("\n".join(x))
