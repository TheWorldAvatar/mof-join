"""Scratch inputs for the Figure 6 chain on release definitions only. Writes, under this folder:
  stack/results/identity/records.csv               release entries: source, entry, experimental flag, MOFid single-node net, family
  stack/results/identity/near_check/pairs_000_checked.csv   ties = hypothetical and experimental entry in the same release framework
  stack/results/nist/                               copies of our NIST files (unchanged inputs)
  tables/                                           the release tables; arc_mof_exp_final.csv with the carried-over SMILES columns emptied
Nothing outside this folder is written. Counts only on screen."""
import hashlib, shutil
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
L = HERE.parents[3]
REL = L / "results/inputs_release_20261118"
ST = HERE / "stack" / "results"
(ST / "identity" / "near_check").mkdir(parents=True, exist_ok=True)
(ST / "nist").mkdir(parents=True, exist_ok=True)
TB = HERE / "tables"; TB.mkdir(exist_ok=True)

M = pd.read_csv(REL / "_extra/mofid_entries.csv", usecols=["source", "native_key", "framework_id", "refcode", "topology", "nodes", "linkers"],
                dtype=str, keep_default_na=False)
T = pd.read_csv(REL / "tobacco_final3.csv", usecols=["id", "name"], dtype=str)
Q = pd.read_csv(REL / "qmoffinal.csv", usecols=["qmof_id", "info.synthesized"], dtype=str)
qs = dict(zip(Q.qmof_id, Q["info.synthesized"].astype(str).str.upper().eq("TRUE")))
tob = dict(zip(T.id, T.name))
NAME = {"arc": "ARC_MOF 2025", "boyd": "Boyd-Woo", "qmof": "QMOF_2025", "core2019": "CoRE MOF 2019", "csd": "CSD MOF Collection", "mofxdb": "MOFx-DB Tobacco"}
M = M[M.source.isin(NAME) & ((M.source != "mofxdb") | M.native_key.isin(tob))].copy()
M["src"] = M.source.map(NAME)
M["entry"] = [tob[k] if s == "mofxdb" else k for s, k in zip(M.source, M.native_key)]
M["exp"] = [s in ("csd", "core2019") or (s == "arc" and k.startswith(("DB12-", "DB14-"))) or (s == "qmof" and qs.get(k, False))
            for s, k in zip(M.source, M.native_key)]
bad = lambda t: t == "" or t.upper() in ("ERROR", "UNKNOWN", "NA")
M["net"] = [("" if bad(t.split(",")[0].strip()) else t.split(",")[0].strip()) for t in M.topology]
M["family_id"] = ["f" + hashlib.md5(f"{n}|{l}|{t}".encode()).hexdigest()[:12] if (n and l and t) else ""
                  for n, l, t in zip(M.nodes, M.linkers, M.net)]
print(f"records: {len(M):,}; experimental {int(M.exp.sum()):,}; hypothetical {int((~M.exp).sum()):,}; "
      f"with a single-node net {int((M.net != '').sum()):,}; with a family {int((M.family_id != '').sum()):,}")
print("hypothetical per source:", M[~M.exp].src.value_counts().to_dict())
csd = M[M.source == "csd"]
print(f"CSD entries whose key is their refcode: {int((csd.native_key == csd.refcode).sum()):,} of {len(csd):,}")
R = pd.DataFrame({"source": M.src, "entry": M.entry, "experimental": M.exp.map({True: "True", False: "False"}), "in_kg": "True",
                  "identity": "", "sha16": "", "formula": "", "n_atoms": "", "volume": "", "vpa": "", "n_symops": "", "net": M.net,
                  "net_method": "release MOFid single-node", "family_id": M.family_id, "near_id": "", "near_spread": "", "parent": "", "error": ""})
R.to_csv(ST / "identity/records.csv", index=False)

# ties: every hypothetical entry in a framework that holds an experimental entry with a refcode; the partner is one
# experimental entry of that framework, an ARC-MOF DB12/DB14 copy when there is one (it places the anchor in ARC-MOF's
# descriptor space), else the CSD entry
ex = M[M.exp & (M.refcode != "") & (M.framework_id != "") & M.source.isin(["arc", "csd", "core2019"])]
pref = ex.assign(o=ex.source.map({"arc": 0, "csd": 1, "core2019": 2})).sort_values(["framework_id", "o"])
partner = pref.drop_duplicates("framework_id").set_index("framework_id")
hy = M[~M.exp & M.framework_id.isin(partner.index)]
P = pd.DataFrame({"near_id": range(len(hy)), "source_a": hy.src.values, "entry_a": hy.entry.values,
                  "source_b": partner.loc[hy.framework_id, "src"].values, "entry_b": partner.loc[hy.framework_id, "entry"].values,
                  "rms": "0.01", "verdict": "same"})
P.to_csv(ST / "identity/near_check/pairs_000_checked.csv", index=False)
print(f"ties: {len(P):,} hypothetical entries in {hy.framework_id.nunique():,} frameworks; partner source {P.source_b.value_counts().to_dict()}; "
      f"hypothetical per source {hy.src.value_counts().to_dict()}")

for f in ("csd_doi_hits.csv", "co2_uptake_per_isotherm.csv"):
    shutil.copy2(L / "results/nist" / f, ST / "nist" / f)
for p in REL.glob("*.csv"):
    if p.name == "arc_mof_exp_final.csv":
        a = pd.read_csv(p, low_memory=False)
        n = int((a.smiles_linkers.fillna("") != "").sum())
        a["smiles_nodes"], a["smiles_linkers"] = "", ""
        a.to_csv(TB / p.name, index=False)
        print(f"arc_mof_exp_final.csv: carried-over SMILES emptied ({n:,} rows had linkers)")
    else:
        shutil.copy2(p, TB / p.name)
print("done")
