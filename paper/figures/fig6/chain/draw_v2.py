"""Figure 6 from the tables of the chain. Usage: draw_v2.py REALISED_DIR OUT_DIR [fig6 options]
A copy of paper_figures/fig6/fig6.py (scripts/fig6_release.py, written here) with three changes, run as if it were the
original file (so its paths resolve): (1) with --pick the two picks keep the titles "clearly higher, already made" / "clearly
higher, not in the CSD"; (2) from the C1 row down the funnel counts only variants of anchors that meet C1; (3) "among the
100 nearest" comes before "not in the CSD", so the CSD row counts only searched candidates. Each example also takes the
release anchors of its own release framework (the release ties a framework through one partner entry)."""
import sys, types
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent; L = HERE.parents[3]
ORIG = L / "paper_figures/fig6/fig6.py"
src = ORIG.read_text(encoding="utf-8")
reps = [
 ('        s2_rule, rule = "given", "given"\n',
  '        s2_rule, rule, win_lab = "given", "nearest-c3", "clearly higher, already made"   # keep the titles\n'),
 ('             ("Variants of the made frameworks", None, None, None),\n'
  '             (None, cnt(c), "linker replaced, fully or in part", C_HYP),        # by one or more linkers (mixed linkers)\n'
  '             (None, cnt(c[comparable]), "comparable simulated CO$_2$", C_HYP),\n'
  '             *([(None, cnt(c3u), "clearly higher uptake (≥1.5×)", C_HYP)] if c3u is not None else []),\n'
  '             (None, cnt(c3), "pores open to CO$_2$" if c3u is not None else "clearly higher uptake (≥1.5×)", C_HYP),\n'
  '             (None, cnt(notcsd_all), "not in the CSD" + (f" ({unsearched} unsearched)" if unsearched else ""), C_HYP),\n'
  '             (None, cnt(near_all), f"among the {a.window} nearest", C_DEC)]',
  '             ("Variants of the made frameworks", None, None, None),\n'
  '             (None, cnt(_cc), "linker replaced, fully or in part", C_HYP),\n'
  '             (None, cnt(_cc[comparable.loc[_cc.index]]), "comparable simulated CO$_2$", C_HYP),\n'
  '             *([(None, cnt(_k(c3u)), "clearly higher uptake (≥1.5×)", C_HYP)] if c3u is not None else []),\n'
  '             (None, cnt(_k(c3)), "pores open to CO$_2$" if c3u is not None else "clearly higher uptake (≥1.5×)", C_HYP),\n'
  '             (None, cnt(_near), f"among the {a.window} nearest", C_HYP),\n'
  '             (None, cnt(_near_nc), "not in the CSD", C_DEC)]'),
 ('    c3_first = c3u if c3u is not None else c3\n',
  '    c3_first = c3u if c3u is not None else c3\n'
  '    _c1r = set(c1.refcode)                                       # variants of C1 anchors only, from the C1 row down\n'
  '    _k = lambda df: df[df.refcode.isin(_c1r)]\n'
  '    _cc = _k(c)\n'
  '    _near = _k(c3)[_k(c3).C2_near == True]\n'
  '    _near_nc = _near[pd.to_numeric(_near.csd_hits, errors="coerce") == 0]\n'
  '    print(f"funnel (C1 anchors): near {_near.entry.nunique()}, not in the CSD {_near_nc.entry.nunique()}; '
  'unsearched among near {int(pd.to_numeric(_near.csd_hits, errors=\'coerce\').isna().sum())}")\n'),
]
reps += [  # light band: lowest to highest record of the made framework (rule set M), only when _BAND is set
 ("    ax.axhline(ref, color=C_MID, lw=0.5)\n",
  "    ax.axhline(ref, color=C_MID, lw=0.5)\n"
  "    if clean and globals().get('_BAND'):\n"
  "        ax.axhspan(*_BAND, color=C_MID, alpha=0.12, lw=0, zorder=0.2)\n"),
]
reps += [  # frameworks are the release's framework ids (no joining of records by matches or chemistry)
 ('    fid = {r_: find(("r", r_)) for r_ in set(M_.refcode) | set(c.refcode)}\n',
  '    fid = {r_: _RELFW.get(str(r_).upper(), r_) for r_ in set(M_.refcode) | set(c.refcode)}   # release framework ids\n'),
]
reps += [  # two labels of the same kind (no made pick): the second one lower, so they do not overprint
 ("    for entry, text, (tx, ty, ha) in marked:", "    _seen = []\n    for entry, text, (tx, ty, ha) in marked:"),
 ("                tx, ty = xlo * 1.4, ref / 3.2\n", "                tx, ty = xlo * 1.4, ref / (3.2 if not _seen else 7.0); _seen.append(1)\n"),
]
for a, b in reps:
    assert src.count(a) == 1, a[:70]
    src = src.replace(a, b)
(HERE / "scripts").mkdir(exist_ok=True)
(HERE / "scripts" / "fig6_release.py").write_text(src, encoding="utf-8")
sys.path[:0] = [str(ORIG.parent), str(ORIG.parent.parent)]
mod = types.ModuleType("fig6"); mod.__file__ = str(ORIG); sys.modules["fig6"] = mod
exec(compile(src, str(ORIG), "exec"), mod.__dict__)
realised, out = Path(sys.argv[1]), Path(sys.argv[2])
M = pd.read_csv(L / "results/inputs_release_20261118/_extra/mofid_entries.csv", usecols=["refcode", "framework_id"], dtype=str, keep_default_na=False)
M = M[M.refcode != ""]; fws = M.groupby(M.refcode.str.upper()).framework_id.agg(set)
mod._RELFW = M.groupby(M.refcode.str.upper()).framework_id.agg(lambda s: s.mode().iloc[0]).to_dict()
import os
# picture overrides for describe(): FIG6_PIC="slug=path;..." uses another picture instead of paper_figures/fig6/linker_<slug>.png
if os.environ.get("FIG6_PIC"):
    _ov = dict(x.split("=", 1) for x in os.environ["FIG6_PIC"].split(";") if "=" in x); _desc = mod.describe
    def _describe(*a, **k):
        d = _desc(*a, **k)
        for s, p in _ov.items():
            if Path(d["picture"]).name == f"linker_{s}.png": d["picture"] = p
        return d
    mod.describe = _describe
if os.environ.get("FIG6_BAND"):                       # "lo,hi" in mmol/g
    mod._BAND = tuple(float(x) for x in os.environ["FIG6_BAND"].split(","))
E = pd.read_csv(realised / "anchors_evidence.csv", dtype=str)
# Al fumarate (MIL-53(Al)-FA, release framework of the CoRE MOF 2019 copy DB12-DOYBEA_freeONLY): a further example, not drawn by default
mod.EXAMPLES["alfum"] = dict(name="Al fumarate", refcodes=("DOYBEA",), variant_refcode="DOYBEA", metal="Al",
                             picture="DOYBEA_hofmann.png", cell=None, cif="none", variants=[], anchor_entry="DB1-Al2O6-BTC_A-fum_B_No1")
for ex in mod.EXAMPLES.values():
    mine = set().union(*[fws.get(r.upper(), set()) for r in ex["refcodes"]])
    extra = [r for r in E.refcode if fws.get(r.upper(), set()) & mine and r not in ex["refcodes"]]
    ex["refcodes"] = list(ex["refcodes"]) + extra
    if ex.get("variant_refcode") not in set(E.refcode) and extra:
        ex["variant_refcode"] = extra[0]
out.mkdir(parents=True, exist_ok=True)
sys.argv = ["fig6.py", "--realised", str(realised), "--core-csv", str(L / "results/inputs_release_20261118/core2019final2.csv"),
            "--out", str(out), "--si-out", str(out)] + sys.argv[3:]
mod.main()
