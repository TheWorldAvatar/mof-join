"""Per-structure nets from the experimental CrystalNets run, for Figure 5.

Usage (run_exp.sh calls it): python crystalnets_pilot/export_exp_nets.py crystalnets_pilot/work_exp crystalnets_pilot/nets_exp.csv
Writes source, entry, crystalnets_all (and crystalnets_single when that clustering was run) and warning: the CrystalNets
result without the clustering prefix ('pcu', an unnamed net's topological genome, or the interpenetration text), '' if it
failed, and CrystalNets' own complaint about the input if it had one (shares.py leaves those structures out).
figures/fig5/shares.py reads the file when it exists. Prints coverage and run time per source.
"""
import csv, re, sys
import pandas as pd

w, out = sys.argv[1], sys.argv[2]
m = pd.read_csv(f"{w}/manifest.csv", dtype=str, keep_default_na=False)
r = pd.read_csv(f"{w}/crystalnets_v2.tsv", sep="\t", dtype=str, keep_default_na=False, quoting=csv.QUOTE_NONE)


def key(s):
    s = re.sub(r"^\s*\w+(, \w+)*:\s*", "", s or "").strip()
    return "" if not s or "FAIL" in s.upper() else s


r["key"] = r.result.map(key)
p = r.pivot_table(index="entry", columns="clustering", values="key", aggfunc="first").reset_index()
p = p.rename(columns={"SingleNodes": "crystalnets_single", "AllNodes": "crystalnets_all"})
wn = r.groupby("entry").warning.agg(lambda s: "; ".join(sorted({x for v in s for x in v.split("; ") if x})))
t = m[["source", "entry"]].merge(p, on="entry", how="left").merge(wn.reset_index(), on="entry", how="left").fillna("")
t.to_csv(out, index=False)
r = r.merge(m[["source", "entry"]], on="entry", how="left")
r["s"] = pd.to_numeric(r.seconds, errors="coerce")
rcsr = re.compile(r"^[a-z]{3,4}(-[a-z0-9]+)?(, [A-Z]{3})?$")
print(f"{len(t):,} structures in the manifest, {t.crystalnets_all.ne('').sum():,} with a result -> {out}")
for (src, cl), g in r.groupby(["source", "clustering"]):
    print(f"  {src}, {cl}: {len(g):,} runs; RCSR-named {g.key.str.match(rcsr).mean():.1%}, other net {(g.key.ne('') & ~g.key.str.match(rcsr)).mean():.1%}, "
          f"no net {g.key.eq('').mean():.1%}, CrystalNets warning {g.warning.ne('').mean():.1%}; "
          f"median {g.s.median():.2f} s, total {g.s.sum() / 3600:.1f} CPU h")
