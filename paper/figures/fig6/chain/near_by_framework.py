"""Which release framework the 58 near candidates belong to, named by fig6.py's EXAMPLES where possible. Counts only."""
import re, sys
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent; L = HERE.parents[3]
sys.path.insert(0, str(L / "paper_figures/fig6")); sys.path.insert(0, str(L / "paper_figures"))
import fig6  # noqa: E402
REL = L / "results/inputs_release_20261118"
M = pd.read_csv(REL / "_extra/mofid_entries.csv", usecols=["refcode", "framework_id"], dtype=str, keep_default_na=False)
fw_of = M[M.refcode != ""].groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0])
name_of = {}
for k, ex in fig6.EXAMPLES.items():
    for r in ex["refcodes"]:
        if r.upper() in fw_of: name_of[fw_of[r.upper()]] = ex["name"]
c = pd.read_csv(HERE / "out_near/candidates.csv", low_memory=False)
E = pd.read_csv(HERE / "out/anchors_evidence.csv")
c["fw"] = c.refcode.str.upper().map(fw_of)
letters = {}
def nm(f):
    if f in name_of: return name_of[f]
    letters.setdefault(f, f"framework {chr(65 + len(letters))}"); return letters[f]
c["name"] = c.fw.map(nm)
print("58 near candidates (C3, among the 100 nearest) per anchor framework:", c.groupby("name").entry.nunique().to_dict(), "| rows", len(c))
print("anchors meeting C1 (release):", int((E.C1 == True).sum()), "of", len(E), "; by framework:",
      sorted({nm(fw_of.get(r.upper(), "")) for r in E.refcode[E.C1 == True]}))
print("C1 anchors by framework among the near candidates:", sorted(set(c.name[c.refcode.isin(E.refcode[E.C1 == True])])))
nb = (L / "results/figures_check_20261118/release_mofid/fig6/fig6_numbers.md").read_text(encoding="utf-8")
fin = set(re.findall(r"^- (\S+) \(", nb, flags=re.M))
sel = (L / "results/figures_check_20261118/release_mofid/fig6/selected.json").read_text(encoding="utf-8")
picks = set(re.findall(r'"entry": "([^"]+)"', sel))
print(f"current final entries {len(fin)}: among the 58 {len(fin & set(c.entry))}; current picks {len(picks)}: among the 58 {len(picks & set(c.entry))}")
print("examples defined in fig6.py:", {k: v["name"] for k, v in fig6.EXAMPLES.items()})
print("example refcodes in the release anchors:", {v["name"]: int(E.refcode.isin(v["refcodes"]).sum()) for v in fig6.EXAMPLES.values()})
