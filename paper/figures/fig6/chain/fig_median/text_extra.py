"""Extra numbers for the text (P2 run), appended to text_numbers_median.md. Counts, release names, hypothetical names only."""
import re
from pathlib import Path
import numpy as np, pandas as pd
G = Path(__file__).resolve().parent; F = G.parent; L = F.parents[3]
O = F / "out_median_p2"; REL = L / "results/inputs_release_20261118"
M = pd.read_csv(REL / "_extra/mofid_entries.csv", usecols=["source", "native_key", "framework_id", "refcode", "topology", "nodes", "linkers"], dtype=str, keep_default_na=False)
fw = M[M.refcode != ""].groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
arc = pd.read_csv(REL / "arc_mof_exp_final.csv", usecols=["Name", "post_combustion_vsa_mmol_g_uptake"], low_memory=False).drop_duplicates("Name").set_index("Name")
E = pd.read_csv(O / "anchors_evidence.csv"); E["fw"] = E.refcode.str.upper().map(fw)
def names(f_): return sorted({x.strip() for v in E[E.fw == f_].names.dropna() for x in str(v).split(";") if x.strip() and "[" not in x})
def nm(f_): return {fw["WIDQEG"]: "MIL-47(V)", fw["DOYBEA"]: "aluminium fumarate (MIL-53(Al)-FA)"}.get(f_) or (names(f_)[0] if names(f_) else f"unnamed ({str(f_)[-4:]})")
def recs(f_):
    return arc.loc[arc.index.intersection(M[(M.framework_id == f_) & (M.source == "arc")].native_key)].post_combustion_vsa_mmol_g_uptake.dropna()
c = pd.read_csv(O / "candidates.csv", low_memory=False, dtype={"removed_by_measured_relative": str})
for k in ("C2_near", "C3", "C3_uptake_only", "pores_open"):
    c[k] = c[k].astype(str).str.upper().eq("TRUE")
c["fw"] = c.refcode.astype(str).str.upper().map(fw)
c1 = set(E.refcode[E.C1 == True]); k = c[c.refcode.isin(c1)]
out = ["", "## Further numbers (text_extra.py)", ""]
# pore test among the 100 nearest
pt = k[k.C3_uptake_only & ~k.pores_open & k.C2_near].drop_duplicates("entry")
out.append(f"- pore test, among the 100 nearest: {len(pt)} ({pt.fw.map(nm).value_counts().to_dict()}); all pass their own framework and the measured "
           f"relatives (by construction of C3_uptake_only); ratio {(pt.co2_candidate / pt.co2_anchor).min():.2f}-{(pt.co2_candidate / pt.co2_anchor).max():.2f}; "
           f"CSD not searched (they fail C3 on the pores), so 'would otherwise be final' = up to {len(pt)}")
# MIL-47(V) records and look-alikes
mil = fw["WIDQEG"]; u = recs(mil)
out.append(f"- MIL-47(V) framework: {len(u)} ARC-MOF records ({u.min():.2f}-{u.max():.2f} mmol/g); 28 drawn as red triangles besides the origin")
NK = pd.read_csv(O / "nearest_k.csv"); NK["fw"] = NK.refcode.astype(str).str.upper().map(fw)
mk = M[M.framework_id == mil]; sig = set(zip(mk.nodes, mk.topology.str.split(",").str[0], mk.linkers))
ent = M[M.source == "arc"].set_index("native_key")
nb100 = NK[(NK.fw == mil) & (NK["rank"] <= 100)]
look = [n for n in nb100.neighbour if n in ent.index and (ent.loc[n, "nodes"], ent.loc[n, "topology"].split(",")[0], ent.loc[n, "linkers"]) in sig
        and ent.loc[n, "framework_id"] != mil]
lf = pd.Series([ent.loc[n, "framework_id"] for n in look]).value_counts()
out.append(f"- among MIL-47(V)'s 100 nearest, records with its building units and net in OTHER release frameworks: {len(look)} "
           f"(in {len(lf)} framework(s): " + "; ".join(f"{nm(f_)} {n} records, matched framework {f_ in set(E.fw)}, measured {f_ in set(E.fw[E.C1 == True])}" for f_, n in lf.items()) + ")")
for f_ in set(E.fw):
    if f_ != mil and any("MIL47" in x or "MIL-47" in x for x in names(f_)):
        r_ = recs(f_)
        out.append(f"- second framework named MIL-47 in the release: {len(r_)} ARC-MOF records, median {r_.median():.2f}; among the 33 matched: yes; "
                   f"measured (C1): {bool(E[E.fw == f_].C1.any())}")
mb = c[(c.fw == mil) & (c.by == "Cc1cc(C(=O)[O-])ccc1C(=O)[O-]") & (c.rank_block <= 100)].drop_duplicates("entry")
out.append(f"- MIL-47(V) with methyl-BDC among the 100 nearest: {len(mb)}, uptake {mb.co2_candidate.min():.2f}-{mb.co2_candidate.max():.2f} mmol/g")
# measured frameworks and frameworks with building blocks
out.append("- the 10 measured frameworks (release name; measurement; reference):")
for f_ in sorted(set(k.fw.dropna()), key=nm):
    e = E[E.fw == f_]
    kinds = sorted({*(["WS24 label"] if e.water_label.notna().any() else []), *(["decomposition T"] if e.measured_Td_C.notna().any() else []),
                    *([f"NIST CO2 ({int(e.nist_isotherms.max())})"] if (e.nist_isotherms > 0).any() else [])})
    ref = sorted(k[k.fw == f_].co2_anchor.dropna().round(2).unique().tolist())
    out.append(f"  - {nm(f_)}: {', '.join(kinds) or '-'}; reference {ref}")
out.append("- the 20 frameworks with building blocks: " + "; ".join(sorted(nm(f_) for f_ in set(c.fw.dropna()))))
T = pd.read_csv(O / "ties.csv"); S = T[T.tie.isin(["exact copy", "version"])]
out.append(f"- the 111 matched entries by database: {S.source.value_counts().to_dict()}")
near = k[k.C3 & k.C2_near].drop_duplicates("entry")
out.append(f"- CSD for the {len(near)} near: {near.groupby(['metals', 'csd_linker']).ngroups} distinct metal + linker searches; with hits "
           f"{int((pd.to_numeric(near.csd_hits, errors='coerce') > 0).sum())}")
nb = (G / "fig6_numbers.md").read_text(encoding="utf-8")
pa = re.search(r"Per anchor \(decorated.*?\n\n(.*?)\n\n", nb, flags=re.S)
if pa:
    rows = [r.split("|") for r in pa.group(1).splitlines()[2:]]
    vals = {r[1].strip(): (int(r[2]), float(r[3])) for r in rows if len(r) > 3}
    mil_ref = [r for r in vals if r.upper() in fw.index and fw[r.upper()] == mil]
    lo = min(vals, key=lambda r: vals[r][1] if vals[r][0] >= 5 else 9)
    out.append(f"- SI Fig 3 per anchor: MIL-47(V) median factor {[vals[r] for r in mil_ref]}; lowest median with >= 5 variants: "
               f"{nm(fw.get(lo.upper(), lo))} ({vals[lo][0]} variants, median {vals[lo][1]:.2f})")
s4 = (G / "si_fig4_numbers.md").read_text(encoding="utf-8")
out.append(f"- SI Fig 4 panel b: {s4[s4.find('## (b)'):].count(chr(10) + '| DB')} UiO-66 variants marked; panel a rows: "
           + " ; ".join(l for l in s4.splitlines() if l.startswith("| DB1-Uio66Zr")))
(G / "text_numbers_median.md").write_text((G / "text_numbers_median.md").read_text(encoding="utf-8") + "\n".join(out) + "\n", encoding="utf-8")
print("\n".join(out))
