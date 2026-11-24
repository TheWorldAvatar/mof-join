"""Part 4 redone: results/identity/facts formulas are reduced, so scale by n_atoms. Per metal atom, every fused-
cyclobutyl variant of SI Fig 3 against (a) its reference record and (b) for DB1 MIL-47(V) entries the DB1 BDC parent.
Counts, hypothetical names and release framework names only."""
import re, runpy
from pathlib import Path
import numpy as np, pandas as pd
G = Path(__file__).resolve().parent; L = G.parents[4]
ns = {"__file__": str(G / "si3_cyclobutyl.py")}
src = (G / "si3_cyclobutyl.py").read_text(encoding="utf-8").split("# 2. pores")[0]       # reuse the table set-up only
exec(compile(src.replace('(G / "si3_cyclobutyl.out").write_text', "#"), "si3_setup", "exec"), ns)
D, CB, ME = ns["D"], ns["CB"], ns["ME"]
facts = pd.concat([pd.read_csv(L / f"results/identity/facts/{n}.csv", usecols=["entry", "formula", "volume", "n_atoms"]) for n in ("ARC_MOF_2025", "Boyd-Woo")]).drop_duplicates("entry").set_index("entry")
AW = {"C": 12.011, "H": 1.008, "O": 15.999, "N": 14.007, "F": 18.998, "Cl": 35.45, "Br": 79.904, "I": 126.90, "S": 32.06,
      "Zr": 91.224, "V": 50.942, "Al": 26.982, "Cu": 63.546, "Zn": 65.38, "Co": 58.933, "Ni": 58.693, "Mg": 24.305, "Fe": 55.845, "Mn": 54.938, "Cr": 51.996, "Ti": 47.867}
MET = {"Zr", "V", "Al", "Cu", "Zn", "Co", "Ni", "Mg", "Fe", "Mn", "Cr", "Ti", "Cd", "In", "Sc", "Ga"}
def cell(n):
    for key in (n, re.sub(r"^DB\d+-", "", str(n))):
        if key in facts.index:
            r = facts.loc[key]; d = {el: int(c) if c else 1 for el, c in re.findall(r"([A-Z][a-z]?)(\d*)", r.formula)}
            k = r.n_atoms / sum(d.values()); full = {el: v * k for el, v in d.items()}
            met = [el for el in full if el in MET]
            if len(met) != 1: return None
            m = full[met[0]]; mass = sum(AW[el] * v for el, v in full.items())
            return dict(per={el: v / m for el, v in full.items()}, metal=met[0], density=mass / (r.volume * 0.6022), vol_per_metal=r.volume / m)
    return None
def delta(a, b):
    return {el: round(a["per"].get(el, 0) - b["per"].get(el, 0), 2) for el in set(a["per"]) | set(b["per"]) if abs(a["per"].get(el, 0) - b["per"].get(el, 0)) > 0.01}
fmt = lambda d: "".join(f"{el}{v:+g} " for el, v in sorted(d.items(), key=lambda x: ("CHNO".find(x[0]) if x[0] in "CHNO" else 9, x[0]))) or "none"
out = ["## 4 (redone). Fused-cyclobutyl variants: composition change per metal atom (public cells, results/identity/facts)", ""]
s = D[D.type == CB].copy()
parent_mil = cell("DB1-MIL47V-BDC_B_No1")
rows = []
for r in s.itertuples():
    a = cell(r.entry); b = cell(r.ref_record) if isinstance(r.ref_record, str) else None
    rows.append(dict(framework=r.fwn, entry=r.entry, source=r.source, ratio=round(r.ratio, 2), uptake=round(r.co2_candidate, 2),
                     vs_reference=fmt(delta(a, b)) if a and b else "-",
                     vs_DB1_BDC_parent=fmt(delta(a, parent_mil)) if a and r.entry.startswith("DB1-MIL47V") else "-",
                     density=round(a["density"], 3) if a else np.nan, density_ref=round(b["density"], 3) if b else np.nan,
                     tokens=re.sub(r"^DB1-MIL47V-|_No\d+$", "", r.entry) if r.entry.startswith("DB1-") else ""))
T = pd.DataFrame(rows)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 100)
out.append(T.sort_values(["framework", "ratio"], ascending=[True, False]).to_string(index=False)); out.append("")
out.append("Per-metal change of the variant against the DB1 BDC parent, MIL-47(V) DB1 entries (1 linker per V): " + str(T[T.vs_DB1_BDC_parent != "-"].vs_DB1_BDC_parent.value_counts().to_dict()))
out.append("DB1 linker tokens of the MIL-47(V) fused-cyclobutyl entries: " + str(T[T.tokens != ""].tokens.value_counts().to_dict()))
out.append(f"MIL-47(V) DB1 BDC parent: density {parent_mil['density']:.3f} g/cm3, volume per V {parent_mil['vol_per_metal']:.1f} A3")
out.append("Expected per linker: fused cyclobutyl +C2H2 (26.04); fused saturated six-ring +C4H6 (54.09); dimethyl +C2H4 (28.05). "
           "For mixed linkers (two tokens) the per-V change is the mean of the two linkers' changes.")
# methyl for comparison: density change
m = D[(D.type == ME)]
dm = [(cell(e), cell(rr) if isinstance(rr, str) else None) for e, rr in zip(m.entry, m.ref_record)]
out.append(f"density variant/reference median: fused cyclobutyl {np.nanmedian([a['density'] / b['density'] for a, b in [(cell(e), cell(rr) if isinstance(rr, str) else None) for e, rr in zip(s.entry, s.ref_record)] if a and b]):.2f}; "
           f"methyl {np.nanmedian([a['density'] / b['density'] for a, b in dm if a and b]):.2f}")
txt = "\n".join(out); (G / "si3_cyclobutyl.out").write_text((G / "si3_cyclobutyl.out").read_text(encoding="utf-8") + "\n" + txt + "\n", encoding="utf-8"); print(txt)
