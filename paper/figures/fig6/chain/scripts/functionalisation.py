"""Which functionalisations raise simulated CO2 uptake around realised anchors, and what the measurements say.

Reads results/realised_hyp/candidates.csv (recommend.py) and results/nist/co2_uptake_per_isotherm.csv.
1. Each candidate is sorted by the kind of linker change, by RDKit substructure match of the anchor's linker in the new
   one: 'substituents on same linker', 'ring fused onto same linker', or 'different backbone'.
2. For decorated candidates the added groups are cut out (ReplaceCore) and named; the ratio candidate / anchor simulated
   CO2 (same source and method, as in C3) is summarised per group type and per anchor.
3. Measured side: NIST CO2 isotherms at ~298 K, median q at 0.15 bar, for the anchors' parents and their functionalised
   versions found by material name (UiO-66, MOF-5/IRMOF-1, MIL-47, MIL-53). Names, not structures: indicative only.
Writes results/realised_hyp/functionalisation/{kinds.csv,groups.csv,by_anchor.csv,nist_functionalised.csv}.

  python3 realised_hyp/functionalisation.py   # from the top folder
"""
import argparse, collections, re
from pathlib import Path
import pandas as pd
from rdkit import Chem, RDLogger

RDLogger.DisableLog("rdApp.*")
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--stack", default=str(Path(__file__).resolve().parent.parent))
ap.add_argument("--out", default="", help="output folder (default <stack>/results/realised_hyp); a separate folder keeps a run on other tables apart")
a = ap.parse_args()
S = Path(a.stack); R = Path(a.out) if a.out else S / "results" / "realised_hyp"; OUT = R / "functionalisation"; OUT.mkdir(exist_ok=True)

# ARC-MOF DB1 linker tokens as acids (IRMOF-n numbering), same list as csd_not_made.py
DB1 = {"BDC": "OC(=O)c1ccc(cc1)C(=O)O", "irmof2": "OC(=O)c1ccc(C(=O)O)c(Br)c1", "irmof3": "OC(=O)c1ccc(C(=O)O)c(N)c1",
       "irmof6": "OC(=O)c1ccc(C(=O)O)c2c1CC2", "irmof7": "OC(=O)c1ccc(C(=O)O)c2ccccc12", "irmof8": "OC(=O)c1ccc2cc(C(=O)O)ccc2c1",
       "irmof10": "OC(=O)c1ccc(cc1)-c1ccc(cc1)C(=O)O", "irmof12": "OC(=O)c1cc2CCc3cc(C(=O)O)cc4CCc(c1)c2c34",
       "irmof14": "OC(=O)c1cc2ccc3cc(C(=O)O)cc4ccc(c1)c2c34", "irmof16": "OC(=O)c1ccc(cc1)-c1ccc(cc1)-c1ccc(cc1)C(=O)O",
       "irmof20": "OC(=O)c1cc2sc(C(=O)O)cc2s1", "ADC": "OC(=O)C#CC(=O)O"}   # ADC: acetylenedicarboxylate (mixed-linker DB1 names)
NAME = {"*N": "amino", "*O": "hydroxy", "*OC": "methoxy", "*C": "methyl", "*CC": "ethyl", "*F": "fluoro", "*Cl": "chloro",
        "*Br": "bromo", "*I": "iodo", "*[N+](=O)[O-]": "nitro", "*C#N": "cyano", "*C(=O)O": "carboxylic acid", "*C=O": "formyl",
        "*C(C)=O": "acetyl", "*CO": "hydroxymethyl", "*S(O)(O)O": "sulfonic acid", "*C(N)=O": "amide", "*SC": "methylthio",
        "*NC": "methylamino", "*C(=O)OC": "methyl ester", "*OCCC": "propoxy", "*:cccc:*": "fused benzo",
        "*CC*": "fused cyclobutyl (IRMOF-6)"}


def mol(s):
    m = Chem.MolFromSmiles(DB1.get(s, s).replace("[O-]", "O"))
    if m is None:
        m = Chem.MolFromSmiles(DB1.get(s, s).replace("[O-]", "O"), sanitize=False)
        if m is not None:
            m.UpdatePropertyCache(strict=False); Chem.GetSymmSSSR(m)
    return m


def kind_and_groups(old, new):
    if not isinstance(new, str):
        return "unparsed", ""
    if "; " in new:                                   # mixed linkers: the kind of each new linker decides
        kinds = [kind_and_groups(old, p)[0] for p in new.split("; ")]
        return ("mixed linkers, decorated" if all(k in ("substituents on same linker", "ring fused onto same linker") for k in kinds)
                else "mixed linkers, new backbone"), ""
    mo, mn = mol(old), mol(new)
    if mo is None or mn is None:
        return "unparsed", ""
    q = Chem.MolFromSmarts(Chem.MolToSmarts(mo))
    if not mn.HasSubstructMatch(q):
        return "different backbone", ""
    ms = set(mn.GetSubstructMatch(q))
    fused = any(len(set(r) & ms) >= 2 and not set(r) <= ms for r in mn.GetRingInfo().AtomRings())
    r = Chem.ReplaceCore(mn, q, labelByIndex=False)
    frags = [re.sub(r"\[\d*\*\]", "*", Chem.MolToSmiles(f)) for f in Chem.GetMolFrags(r, asMols=True, sanitizeFrags=False)] if r else []
    cnt = collections.Counter(frags)
    g = " + ".join(f"{n}x {k}" if n > 1 else k for k, n in sorted(cnt.items()))
    return ("ring fused onto same linker" if fused else "substituents on same linker"), g


def gtype(g):
    parts = [re.sub(r"^\d+x ", "", p) for p in g.split(" + ")] if g else []
    return " + ".join(sorted({NAME.get(p, "fused, substituted" if p.startswith("*:") else p) for p in parts}))


c = pd.read_csv(R / "candidates.csv")
kg = [kind_and_groups(o, n) for o, n in zip(c.replaced, c.by)]
c["kind"] = [k for k, _ in kg]; c["groups"] = [g for _, g in kg]; c["type"] = c.groups.map(gtype)
c["ratio"] = c.co2_candidate / c.co2_anchor
c["worst_rank"] = c[["rank_block", "rank_plain", "rank_rank"]].max(axis=1)
c[["refcode", "source", "entry", "kind", "groups", "type", "ratio", "worst_rank", "C3"]].to_csv(OUT / "kinds.csv", index=False)
print("kind of linker change (all C2 candidates / passing C3):")
print(pd.concat([c.kind.value_counts().rename("all"), c[c.C3 == True].kind.value_counts().rename("C3")], axis=1).fillna(0).astype(int).to_string())

d = c[c.kind.isin(["substituents on same linker", "ring fused onto same linker"]) & c.ratio.notna()]
G = d.groupby("type").agg(n=("entry", "size"), anchors=("refcode", "nunique"), median_ratio=("ratio", "median"),
                          min_ratio=("ratio", "min"), max_ratio=("ratio", "max"), share_higher=("ratio", lambda r: (r > 1).mean()))
G.sort_values("median_ratio", ascending=False).round(2).to_csv(OUT / "groups.csv")
d.pivot_table(index="type", columns="refcode", values="ratio", aggfunc="median").round(2).to_csv(OUT / "by_anchor.csv")
print(f"\n{len(d)} decorated candidates with simulated CO2 around {d.refcode.nunique()} anchors; per group type:")
print(G.sort_values("median_ratio", ascending=False).round(2).to_string())

i = pd.read_csv(S / "results" / "nist" / "co2_uptake_per_isotherm.csv")
i = i[i.temperature_K.between(290, 310)]
m = i[i.material.astype(str).str.contains(r"uio-?66|mil-?47|mil-?53|irmof|mof-?5\b", case=False, regex=True)]
N = m.groupby("material").agg(isotherms=("isotherm_id", "size"), papers=("paper_doi", "nunique"),
                              q015_median=("q_0.15bar", "median"), q1_median=("q_1.0bar", "median")).round(3)
N.to_csv(OUT / "nist_functionalised.csv")
print(f"\nNIST ~298 K, parents and functionalised versions by name: {OUT / 'nist_functionalised.csv'}")
