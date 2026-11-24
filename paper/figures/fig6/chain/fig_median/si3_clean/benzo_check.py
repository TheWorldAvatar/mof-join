"""Fused benzo in the clean SI Fig 3: who carries it, linker SMILES validity, and cell composition per metal against
the framework's reference record (public cells). Names and counts only."""
import re
from pathlib import Path
import numpy as np, pandas as pd
exec(open(Path(__file__).resolve().parent / "c3_mass.py").read().split("rad = pd.read_csv")[0])
facts2 = pd.read_csv(L / "results/identity/facts/Boyd-Woo.csv", usecols=["entry", "formula", "n_atoms"]).drop_duplicates("entry").set_index("entry")
facts_all = pd.concat([facts, facts2]); facts_all = facts_all[~facts_all.index.duplicated()]
def pm2(n):
    if n not in facts_all.index: return None
    r = facts_all.loc[n]; d = {el: int(c) if c else 1 for el, c in re.findall(r"([A-Z][a-z]?)(\d*)", r.formula)}
    k = r.n_atoms / sum(d.values()); full = {el: v * k for el, v in d.items()}
    met = [el for el in full if el in ("Zr", "V", "Al", "Zn", "Cu")]
    return {el: v / full[met[0]] for el, v in full.items()} if len(met) == 1 else None
exec(open(H / "b_numbers.py").read().split("# B1 per anchor")[0].split("rad = pd.read_csv")[0].replace("H = Path(__file__).resolve().parent; F = H.parents[1]; L = F.parents[3]; O = F / \"out_median_p2\"; C = H / \"out_si3_clean\"", ""))
C_ = H / "out_si3_clean"
c = pd.read_csv(C_ / "candidates.csv", low_memory=False); k = pd.read_csv(O / "functionalisation/kinds.csv", usecols=["refcode", "source", "entry", "kind", "type", "groups"])
c = c.merge(k, on=["refcode", "source", "entry"], how="left")
D = c[c.kind.isin(["substituents on same linker", "ring fused onto same linker"]) & c.co2_candidate.notna() & c.co2_anchor.notna() & c.pores_open.map(lambda v: v is True or v == "True")].copy()
D["ratio"] = D.co2_candidate / D.co2_anchor; D["fw"] = D.refcode.astype(str).str.upper().map(fw); D["fwn"] = D.fw.map(nm)
s = D[D.type == "fused benzo"].drop_duplicates("entry")
print("fused benzo:", len(s), "median", round(s.ratio.median(), 2))
print(s.groupby(["fwn", "source"]).ratio.agg(["size", "median", "min", "max"]).round(2).to_string())
print("groups:", s.groups.value_counts().to_dict())
print("new linker formulas:", s.by.astype(str).map(lambda b: " + ".join(CalcMolFormula(Chem.MolFromSmiles(x.replace("[O-]", "O"))) if Chem.MolFromSmiles(x.replace("[O-]", "O")) else "?" for x in b.split("; "))).value_counts().to_dict())
rows = []
for r in s.itertuples():
    a = pm2(r.entry); b = pm2(r.ref_record) if isinstance(r.ref_record, str) else None
    rows.append(dict(fwn=r.fwn, src=r.source, ratio=round(r.ratio, 2), obs=fmt(sub(a, b)) if a and b else "-"))
T = pd.DataFrame(rows)
print("observed change per metal vs the reference record:", T.groupby(["fwn", "obs"]).size().to_dict())
print("Df variant median", round(s.df_candidate.median(), 2), "reference", round(s.df_anchor.median(), 2))
