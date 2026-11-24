"""C3: radical test and cell composition for the variants the text names. Per metal atom, the variant's cell
(results/identity/facts, reduced formula x n_atoms) against the DB1 parent of its framework (1 linker per metal in UiO-66,
MIL-47(V), MIL-53(Al), Al fumarate), and against what the new linker SMILES (release MOFid) imply. Names and counts only."""
import re
from pathlib import Path
import numpy as np, pandas as pd
from rdkit import Chem, RDLogger
from rdkit.Chem.rdMolDescriptors import CalcMolFormula
RDLogger.DisableLog("rdApp.*")
H = Path(__file__).resolve().parent; F = H.parents[1]; L = F.parents[3]; O = F / "out_median_p2"
AW = {"C": 12.011, "H": 1.008, "O": 15.999, "N": 14.007, "F": 18.998, "Cl": 35.45, "Br": 79.904, "I": 126.90, "S": 32.06,
      "Zr": 91.224, "V": 50.942, "Al": 26.982}
facts = pd.read_csv(L / "results/identity/facts/ARC_MOF_2025.csv", usecols=["entry", "formula", "n_atoms"]).drop_duplicates("entry").set_index("entry")
def per_metal(n):
    if n not in facts.index: return None
    r = facts.loc[n]; d = {el: int(c) if c else 1 for el, c in re.findall(r"([A-Z][a-z]?)(\d*)", r.formula)}
    k = r.n_atoms / sum(d.values()); full = {el: v * k for el, v in d.items()}
    met = [el for el in full if el in ("Zr", "V", "Al")]
    return {el: v / full[met[0]] for el, v in full.items()} if len(met) == 1 else None
def fdict(smi):
    m = Chem.MolFromSmiles(smi.replace("[O-]", "O"))
    if m is None: return None
    return {el: int(c) if c else 1 for el, c in re.findall(r"([A-Z][a-z]?)(\d*)", CalcMolFormula(Chem.AddHs(m)))}
BDC = fdict("OC(=O)c1ccc(cc1)C(=O)O"); FUM = fdict("OC(=O)/C=C/C(=O)O")
sub = lambda a, b: {el: round(a.get(el, 0) - b.get(el, 0), 2) for el in set(a) | set(b) if abs(a.get(el, 0) - b.get(el, 0)) > 0.01}
fmt = lambda d: " ".join(f"{el}{v:+g}" for el, v in sorted(d.items(), key=lambda x: ("CHONS".find(x[0]) if x[0] in "CHONS" else 9))) or "0"
mass = lambda d: sum(AW[el] * v for el, v in d.items())
PARENT = {"Zr": "DB1-Uio66Zr-BDC_A_No1", "V": "DB1-MIL47V-BDC_B_No1"}
rad = pd.read_csv(H / "radical_entries.csv")
radf = dict(zip(rad.entry, np.where(rad.by_flag.notna(), rad.by_flag, rad.mofid_flag)))
c = pd.read_csv(O / "candidates.csv", low_memory=False, usecols=["refcode", "source", "entry", "by", "replaced", "co2_candidate", "C2_near", "C3", "csd_hits", "pores_open", "removed_by_measured_relative", "metals"])
c = c.drop_duplicates("entry").set_index("entry")
fin = ["DB1-Uio66Zr-BDC_A-irmof6_A_No429", "DB1-Uio66Zr-BDC_A-irmof6_A_No233", "DB1-Uio66Zr-irmof6_A-irmof7_A_No21", "DB1-Uio66Zr-irmof6_A-irmof7_A_No1",
       "DB1-Uio66Zr-BDC_A-irmof7_A_No25", "DB1-Uio66Zr-irmof7_A-PEDOT_A_No1", "DB1-Uio66Zr-irmof7_A-TED_A_No1",
       "DB5-hypotheticalMOF_1002301_0_0_3_13_7_0", "DB5-hypotheticalMOF_1002240_0_0_3_13_9_12"]
fin = [e if e in c.index else next((x for x in c.index if x.startswith(e)), e) for e in fin]
other = ["DB1-MIL47V-BDC_B_No4", "DB5-hypotheticalMOF_1000004_0_0_3_9_9_7", "DB1-MIL47V-ADC_B-BDC_B_No558", "DB1-Uio66Zr-irmof6_A_No4"]
other = [e if e in c.index else next((x for x in c.index if x.startswith(e)), e) for e in other]
cc = c.copy(); 
for k_ in ("C2_near", "pores_open"): cc[k_] = cc[k_].astype(str).str.upper().eq("TRUE")
alf = cc[cc.removed_by_measured_relative.notna() & cc.C2_near & cc.pores_open & cc.metals.astype(str).str.contains("Al")].index.tolist()
rows = []
for grp, ents in (("final", fin), ("pick/methyl-BDC near", other[:3]), ("SI Fig 4 panel a", other[3:]), ("Al fumarate near", alf)):
    for e in ents:
        if e not in c.index: rows.append(dict(group=grp, entry=e, note="not in candidates")); continue
        r = c.loc[e]; pm = per_metal(e)
        met = [el for el in (pm or {}) if el in ("Zr", "V", "Al")]
        new = [s for s in str(r.by).split("; ") if s and s != "nan"]
        exp_ = [fdict(s) for s in new]; base = FUM if (met and met[0] == "Al" and "fum" in e) else BDC
        if met and met[0] == "Al":
            par = per_metal("DB1-Al2O6-fum_B_No1") if base is FUM else per_metal("DB1-Al2O6-BDC_B_No1")
        else:
            par = per_metal(PARENT.get(met[0])) if met else None
        obs = sub(pm, par) if pm and par else None
        ch = [sub(x, base) for x in exp_ if x]
        mean = {el: round(np.mean([d.get(el, 0) for d in ch]), 2) for el in set().union(*ch)} if ch else {}
        mean = {k: v for k, v in mean.items() if abs(v) > 0.01}
        ok = obs is not None and ch and abs(mass(obs) - mass(mean)) < 1.0
        half = {k: v / 2 for k, v in mean.items()}
        okh = obs is not None and ch and abs(mass(obs) - mass(half)) < 1.0
        rows.append(dict(group=grp, entry=e, flag=radf.get(e, "") or "valid", new_linkers=" + ".join(CalcMolFormula(Chem.MolFromSmiles(s.replace("[O-]", "O"))) if Chem.MolFromSmiles(s.replace("[O-]", "O")) else "?" for s in new),
                         observed_per_metal=fmt(obs) if obs is not None else "-", obs_mass=round(mass(obs), 2) if obs is not None else np.nan,
                         expected_all_1to1=fmt(mean), exp_mass=round(mass(mean), 2),
                         match="all, 1:1" if ok else ("half (part)" if okh else "NO")))
T = pd.DataFrame(rows); pd.set_option("display.width", 300); pd.set_option("display.max_rows", 200); pd.set_option("display.max_colwidth", 60)
out = [T[T.group != "Al fumarate near"].to_string(index=False), "",
       "Al fumarate near (27): " + str(T[T.group == "Al fumarate near"].groupby(["flag", "match"]).size().to_dict()),
       "  observed per Al (mass): " + str(T[T.group == "Al fumarate near"].observed_per_metal.value_counts().head(6).to_dict()),
       "Reference changes per linker: fused cyclobutyl +C2H2 26.04; fused 5-ring +C3H4 40.06; fused 6-ring (saturated) +C4H6 54.09; methyl +CH2 14.03; dimethyl +C2H4 28.05"]
(H / "c3_mass.out").write_text("\n".join(out) + "\n", encoding="utf-8"); print("\n".join(out))
# fitted share of the first new linker (two-linker entries): observed = x*d1 + (1-x)*d2, least squares over elements
fits = []
for r in rows:
    e = r["entry"]
    if e not in c.index or r.get("observed_per_metal", "-") == "-": continue
    new = [s for s in str(c.loc[e].by).split("; ") if s and s != "nan"]
    if len(new) != 2: continue
    pm = per_metal(e); met = [el for el in pm if el in ("Zr", "V", "Al")][0]
    par = per_metal(PARENT[met]) if met in PARENT else None
    if par is None: continue
    obs = sub(pm, par); d1, d2 = sub(fdict(new[0]), BDC), sub(fdict(new[1]), BDC)
    els = sorted(set(obs) | set(d1) | set(d2))
    A = np.array([d1.get(el, 0) - d2.get(el, 0) for el in els]); b = np.array([obs.get(el, 0) - d2.get(el, 0) for el in els])
    x = float(A @ b / (A @ A)) if A @ A else np.nan; res = float(np.abs(A * x - b).max())
    fits.append(f"{e}: share of {CalcMolFormula(Chem.MolFromSmiles(new[0].replace('[O-]', 'O')))} = {x:.3f} (1/6 = 0.167), max residual {res:.3f} atoms per metal")
extra = ["", "Two-linker entries, fitted share of the first linker:"] + fits
(H / "c3_mass.out").write_text((H / "c3_mass.out").read_text(encoding="utf-8") + "\n".join(extra) + "\n", encoding="utf-8"); print("\n".join(extra))
