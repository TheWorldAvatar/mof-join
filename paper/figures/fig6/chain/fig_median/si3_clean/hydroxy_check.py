"""Quick: MIL-47(V) hydroxy variants with ratio > 3 in the clean SI Fig 3 - composition per V against the DB1 BDC parent."""
import re
from pathlib import Path
import pandas as pd, numpy as np
exec(open(Path(__file__).resolve().parent / "c3_mass.py").read().split("rad = pd.read_csv")[0])
c = pd.read_csv(H / "out_si3_clean/candidates.csv", low_memory=False, usecols=["refcode", "source", "entry", "by", "co2_candidate", "co2_anchor", "pores_open"])
k = pd.read_csv(O / "functionalisation/kinds.csv", usecols=["refcode", "source", "entry", "type"])
c = c.merge(k, on=["refcode", "source", "entry"]); c["ratio"] = c.co2_candidate / c.co2_anchor
s = c[(c.type == "hydroxy") & c.entry.str.startswith("DB1-MIL47V") & (c.ratio > 3) & c.pores_open.astype(str).str.upper().eq("TRUE")].drop_duplicates("entry")
par = per_metal("DB1-MIL47V-BDC_B_No1")
for e, b, r in zip(s.entry, s.by, s.ratio):
    pm = per_metal(e); print(e, round(r, 2), fmt(sub(pm, par)) if pm else "-", "| new linker", " + ".join(CalcMolFormula(Chem.MolFromSmiles(x.replace("[O-]", "O"))) for x in str(b).split("; ")))
