"""Draw Figure 6 from the tables of the chain. paper_figures/fig6/fig6.py is imported unchanged; the only change, made
here in memory: each example (MIL-47(V), UiO-66) also takes the refcodes of the release anchors that sit in the same release
framework as its own refcodes, because the release run represents a framework by one partner entry."""
import sys
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent; L = HERE.parents[3]
sys.path[:0] = [str(L / "paper_figures/fig6"), str(L / "paper_figures")]
import fig6  # noqa: E402
M = pd.read_csv(L / "results/inputs_release_20261118/_extra/mofid_entries.csv", usecols=["refcode", "framework_id"], dtype=str, keep_default_na=False)
M = M[M.refcode != ""]
fws = M.groupby(M.refcode.str.upper()).framework_id.agg(set)
E = pd.read_csv(HERE / "out/anchors_evidence.csv", dtype=str)
for k, ex in fig6.EXAMPLES.items():
    mine = set().union(*[fws.get(r.upper(), set()) for r in ex["refcodes"]])
    extra = [r for r in E.refcode if fws.get(r.upper(), set()) & mine and r not in ex["refcodes"]]
    print(f"example {ex['name']}: release anchors added from its framework: {len(extra)}")
    ex["refcodes"] = list(ex["refcodes"]) + extra
    if ex.get("variant_refcode") not in set(E.refcode) and extra:   # the framework's release anchor carries its variants
        ex["variant_refcode"] = extra[0]
        print(f"example {ex['name']}: variants taken from the release anchor of its framework")
sys.argv = ["fig6.py", "--realised", str(HERE / "out"), "--core-csv", str(L / "results/inputs_release_20261118/core2019final2.csv"),
            "--out", str(HERE / "fig"), "--si-out", str(HERE / "fig")] + sys.argv[1:]
fig6.main()
