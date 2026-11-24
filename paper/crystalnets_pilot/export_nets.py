"""Per-record net table from a CrystalNets run: one row per entry, for the identity analysis.

Usage: python crystalnets_pilot/export_nets.py crystalnets_pilot/work crystalnets_pilot/nets_boydwoo.csv "Boyd-Woo"
net_key = the RCSR name when CrystalNets knows one, otherwise its canonical topological genome string
(still a valid identifier for the net), '' if CrystalNets failed.
"""
import re, sys
import pandas as pd
w, out, source = sys.argv[1], sys.argv[2], sys.argv[3]
m = pd.read_csv(f"{w}/manifest.csv", dtype=str, keep_default_na=False)
r = pd.read_csv(f"{w}/crystalnets.tsv", sep="\t", dtype=str, keep_default_na=False)
def key(s):
    s = re.sub(r"^\s*\w+(, \w+)*:\s*", "", s or "").strip()
    return "" if not s or "FAIL" in s.upper() else s
r["key"] = r["result"].map(key)
p = r.pivot_table(index="entry", columns="clustering", values="key", aggfunc="first").reset_index()
p = p.rename(columns={"SingleNodes": "crystalnets_single", "AllNodes": "crystalnets_all"})
t = m[["entry", "build_net", "mofid_net"]].merge(p, on="entry", how="left")
t.insert(0, "source", source)
t["net_key"] = t["crystalnets_single"].fillna("")
t.to_csv(out, index=False)
print(f"{len(t):,} rows -> {out}; RCSR-named {t.net_key.str.fullmatch(r'[a-z]{3}(-[a-z0-9]+)?').mean():.1%}, genome only {(t.net_key.str.len()>8).mean():.1%}, empty {(t.net_key=='').mean():.1%}")
