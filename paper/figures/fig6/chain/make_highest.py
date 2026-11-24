"""out_highest/: the release chain's tables with C3 judged against the HIGHEST simulated record of the anchor's release
framework (instead of the record each candidate is tied to). Only candidates.csv and nearest_k.csv change."""
import shutil
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent; L = HERE.parents[3]
S, D = HERE / "out", HERE / "out_highest"
if D.exists(): shutil.rmtree(D)
shutil.copytree(S, D, ignore=shutil.ignore_patterns("candidates.csv", "nearest_k.csv"))
M = pd.read_csv(L / "results/inputs_release_20261118/_extra/mofid_entries.csv", usecols=["refcode", "framework_id"], dtype=str, keep_default_na=False)
M = M[M.refcode != ""]; fw = M.groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
c = pd.read_csv(S / "candidates.csv", low_memory=False)
c["_fw"] = c.refcode.astype(str).str.upper().map(fw)
# the highest record of the framework WITHIN the variant's own source and method (C3: "from the same source and method");
# rows without an anchor value keep none
top = c.dropna(subset=["co2_anchor"]).groupby(["_fw", "co2_method"]).co2_anchor.max()
old = c.C3.astype(str).str.upper().eq("TRUE")
key = list(zip(c._fw, c.co2_method))
c["co2_anchor"] = [top.get(k, v) if pd.notna(v) else v for k, v in zip(key, c.co2_anchor)]
up = (c.co2_candidate >= 1.5 * c.co2_anchor) & (c.co2_candidate >= c.co2_anchor + 0.5)
po = c.pores_open.astype(str).str.upper().eq("TRUE")
c["C3_uptake_only"], c["C3"] = up, up & po
print(f"C3 as coded {int(old.sum()):,} rows -> against the framework's highest record {int(c.C3.sum()):,} rows")
c.drop(columns="_fw").to_csv(D / "candidates.csv", index=False)
n = pd.read_csv(S / "nearest_k.csv", low_memory=False)
n["_fw"] = n.refcode.astype(str).str.upper().map(fw)
topA = top.xs("ARC-MOF post-combustion uptake", level=1) if "ARC-MOF post-combustion uptake" in top.index.get_level_values(1) else pd.Series(dtype=float)
n["anchor_co2_uptake"] = [topA.get(f, v) if pd.notna(v) else v for f, v in zip(n._fw, n.anchor_co2_uptake)]   # panel c: ARC-MOF uptakes
n["ratio"] = n.co2_uptake / n.anchor_co2_uptake
n.drop(columns="_fw").to_csv(D / "nearest_k.csv", index=False)
print("done")
