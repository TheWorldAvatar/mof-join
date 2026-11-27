"""Which metals and nets experimental and hypothetical MOFs use: the numbers behind Figure 5c and Figure S-nets.

Run from the top folder:
    CSV_DIR=results/inputs_release_20261118_by_framework
    python3 figures/fig5/shares.py --csv-dir "$CSV_DIR"

The metal and topology panels of experimental against hypothetical frameworks, with three rules:
  1. The paper's identity rule: an experimental MOF counts once per exact CSD refcode, a hypothetical
     MOF once per source + entry (no merging within or across sources).
  2. One net assignment for both sides: CrystalNets with all-node clustering. Experimental: CoRE MOF
     2025 topology(AllNodes) (CoRE MOF 2019's all_nodes_topo is MOFid's all-node net, so it is not used),
     plus, once crystalnets_pilot/run_exp.sh has run, our CrystalNets run on the QMOF and CoRE MOF 2019
     structures (crystalnets_pilot/nets_exp.csv) for refcodes CoRE MOF 2025 has no net for.
     Hypothetical: the CrystalNets column of ARC-MOF's all_topology_lists.csv, our CrystalNets run on
     Boyd-Woo (crystalnets_pilot/nets_*.csv) and, from nets_exp.csv, QMOF's hypotheticals.
     MOFid nets, single-node nets and generator names are not mixed. ToBaCCo hypotheticals have no
     CrystalNets net, so they appear in the metal panel only.
  3. Realised hypotheticals marked: hypothetical entries whose full MOFid (net resolved) equals that of
     an experimental structure (the test in repro/fig2_identity.py), counted once per distinct MOFid.
Percentages are of all structures on that side with a value, not only of the categories shown.

Inputs: results/repro/fig2_identity/fig2_identity.csv (every MOF record in the knowledge graph with its
source, refcode, MOFid and experimental flag; written by repro/fig2_identity.py from the local Ontop
endpoint), crystalnets_pilot/nets_arcmof.csv, crystalnets_pilot/nets_boydwoo.csv, and the two CoRE
tables in --csv-dir. Writes shares_numbers.md next to this script (figures/fig5/fig5.py draws panels (b)
and (c) from it) and the standalone bar chart shares to figures/variants/. CSD licence: only counts and
percentages are written.
"""
import argparse, re
from pathlib import Path

import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sys; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import style  # Arial/Helvetica, 7-8 pt text, RSC column widths (figures/style.py)
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

HERE = Path(__file__).resolve().parent
STACK = HERE.parents[1]
C_EXP, C_HYP = "#d1495b", "#9a9a9a"  # same colours as Figure 5
C_DARK, C_MID, C_GRID = "#2D2D2D", "#7A7A7A", "#E5E5E5"
METALS = set("Li Na K Rb Cs Be Mg Ca Sr Ba Sc Ti V Cr Mn Fe Co Ni Cu Zn Y Zr Nb Mo Tc Ru Rh Pd Ag Cd Hf Ta W "
             "Re Os Ir Pt Au Hg Al Ga In Sn Tl Pb Bi La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Th U".split())
ATOM = re.compile(r"\[(?:\d+)?([A-Z][a-z]?)")
BAD_MOFID_NET = re.compile(r"ERROR|UNKNOWN|MISMATCH", re.I)
RCSR = re.compile(r"^(?:[a-z]{3,4}(?:-[a-z0-9]+)?|sqc\d+)$")
MIXED, UNNAMED = "two or more metals", "net not in RCSR"


def metal(mofid):
    """One metal symbol, MIXED, or '' from the metal atoms in the MOFid SMILES."""
    found = {a for a in ATOM.findall(mofid.split(" MOFid-v1")[0]) if a in METALS}
    return "" if not found else found.pop() if len(found) == 1 else MIXED


def mofid_net(mofid):
    i = mofid.find(" MOFid-v1")
    return mofid[i + 10:].split(".")[0] if i >= 0 else ""


def net(x):
    """CrystalNets result -> RCSR name, UNNAMED (a net CrystalNets found but RCSR does not name), or ''."""
    x = str(x).strip()
    if "interpenetrated" in x:  # same net in every subnet -> that net; mixed subnets -> unnamed
        subs = {s.rstrip(",") for s in re.findall(r"AllNodes:\s*([^\s⋅]+)", x)}
        x = subs.pop() if len(subs) == 1 else "0-mixed"
    x = x.lower()
    if re.match(r"^[a-z0-9-]+, [a-z0-9-]+$", x):  # 'sod, SOD': the RCSR name, then the zeolite code
        x = x.split(",")[0]
    if RCSR.match(x):
        return x
    return UNNAMED if re.match(r"^\d-", x) else ""  # unstable, mismatch, non-periodic, errors, blank


def most_common(s):
    s = s[s != ""]
    return s.value_counts().index[0] if len(s) else ""


def csd_ref(entry):
    """CSD refcode in a CoRE MOF 2019 file name ('LIDSEY01_clean_pacman' -> 'LIDSEY01'); '' for files not named by refcode."""
    m = re.match(r"^([A-Z]{6}\d{0,2})_", str(entry))
    return m.group(1) if m else ""


def norm(entry):
    """Entry name for matching a CIF to its knowledge-graph record (CoRE MOF 2019 records carry '_pacman')."""
    return str(entry).strip().lower().removesuffix(".cif").replace("_pacman", "")


def load(csv_dir, nets_exp=None, identity=None):
    df = pd.read_csv(identity or STACK / "results/repro/fig2_identity/fig2_identity.csv", dtype=str, keep_default_na=False)
    df["exp"] = df.is_experimental.str.strip().str.upper().eq("TRUE")
    df["entry"] = df.mof.str.split("/").str[-1]
    df["metal"] = df.mofid.map(metal)
    df["full"] = df.mofid.str.split(";").str[0].str.strip()
    # a record without a MOFid string has no net either: without this, empty strings matched each other as "realised"
    df["resolved"] = df.full.ne("") & ~df.mofid.map(mofid_net).str.contains(BAD_MOFID_NET)

    # experimental: one row per exact refcode (QMOF records without a refcode stay one per record)
    e = df[df.exp].copy()
    e["key"] = np.where(e.refcode != "", "ref:" + e.refcode.str.strip().str.upper(), "rec:" + e.source + "|" + e.mof)
    c25 = pd.read_csv(csv_dir / "CR_CoRE_MOF_2025_merged_output2.csv", usecols=["csd_refcode", "topology(AllNodes)"],
                      dtype=str, keep_default_na=False)
    n25 = c25.assign(n=c25["topology(AllNodes)"].map(net), k="ref:" + c25.csd_refcode.str.strip().str.upper())
    n25 = n25[n25.n != ""].groupby("k").n.agg(most_common)
    E = e.groupby("key").agg(metal=("metal", most_common))
    E["net"] = E.index.map(n25).fillna("")
    E["net_from"] = np.where(E.net != "", "CoRE MOF 2025", "")

    # our CrystalNets run on the public experimental structures (crystalnets_pilot/run_exp.sh), when it has run:
    # fills the refcodes CoRE MOF 2025 has no net for, and checks our run against CoRE MOF 2025 where both exist
    info = dict(own=False)
    if nets_exp is not None and Path(nets_exp).exists():
        x = pd.read_csv(nets_exp, dtype=str, keep_default_na=False)
        if "warning" not in x:
            x["warning"] = ""
        x["n"] = np.where(x.warning.eq(""), x.crystalnets_all.map(net), "")  # CrystalNets distrusted the input: no net
        own = dict(zip(zip(x.source, x.entry.map(norm)), x.n))
        keys = list(zip(e.source, e.entry.map(norm)))
        e["own"] = [own.get(k, "") for k in keys]
        # CoRE MOF 2019 ships up to three files per refcode (clean, freeONLY, manual); the graph holds one of them, so
        # the others are matched by the refcode in their file name (same crystal under the identity rule)
        c19 = x[x.source.eq("CoRE MOF 2019")].assign(key="ref:" + x.entry.map(csd_ref))
        c19 = c19[c19.key.ne("ref:")]
        o = pd.concat([e[["key", "own"]], c19[["key", "n"]].rename(columns={"n": "own"})])
        o = o.groupby("key").own.agg(most_common).reindex(E.index).fillna("")
        both = E.net.ne("") & o.ne("")
        fill = E.net.eq("") & o.ne("")
        E.loc[fill, "net"], E.loc[fill, "net_from"] = o[fill], "our run"
        info = dict(own=True, structures=len(x), warned=int(x.warning.ne("").sum()),
                    own_unnamed=float(o.eq(UNNAMED).sum() / max(o.ne("").sum(), 1)),
                    matched=int(sum(k in own for k in keys)), both=int(both.sum()),
                    agree=float((E.net[both] == o[both]).mean()) if both.any() else float("nan"),
                    filled=int(fill.sum()), filled_named=int((fill & o.ne(UNNAMED)).sum()))

    # hypothetical: one row per source + entry
    h = df[~df.exp].drop_duplicates(["source", "mof"]).copy()
    need = [STACK / "crystalnets_pilot/nets_arcmof.csv", STACK / "crystalnets_pilot/nets_boydwoo.csv"]
    if not all(p.exists() for p in need):
        sys.exit(f"{' and '.join(str(p) for p in need if not p.exists())} not found: the nets of the hypothetical "
                 "structures come from our CrystalNets run (crystalnets_pilot/README.md)")
    arc = pd.read_csv(STACK / "crystalnets_pilot/nets_arcmof.csv", dtype=str, keep_default_na=False)
    bw = pd.read_csv(STACK / "crystalnets_pilot/nets_boydwoo.csv", dtype=str, keep_default_na=False)
    nets = {"ARC_MOF 2025": arc.set_index("entry").crystalnets_net.map(net),
            "Boyd-Woo": bw.set_index("entry").crystalnets_all.map(net)}
    h["net"] = ""
    for src, m in nets.items():
        sel = h.source.eq(src)
        h.loc[sel, "net"] = h.loc[sel, "entry"].map(m).fillna("").values
    if info["own"]:  # QMOF hypotheticals from the same run
        sel = h.source.eq("QMOF_2025")
        h.loc[sel, "net"] = [own.get(("QMOF_2025", norm(n)), "") for n in h.loc[sel, "entry"]]

    # realised hypotheticals: same full MOFid (net resolved) as an experimental record
    exp_full = df.loc[df.exp & df.resolved].groupby("full").refcode.agg(lambda s: sorted({x for x in s if x}))
    r = h[h.resolved & h.full.isin(exp_full.index)].copy()
    full_net = E.net.copy()
    def realised_net(full, g):  # the hypothetical's own CrystalNets net, else the matched experimental one
        own = most_common(g.net)
        if own:
            return own
        return most_common(pd.Series([full_net.get("ref:" + rc, "") for rc in exp_full[full]], dtype=str))
    R = r.groupby("full").agg(metal=("metal", most_common), sources=("source", lambda s: ", ".join(sorted(set(s)))),
                              entries=("entry", lambda s: ", ".join(sorted(s))))
    R["net"] = [realised_net(f, g) for f, g in r.groupby("full")]
    return E, h.set_index(["source", "entry"])[["metal", "net"]], R, info


def shares(E, H, col, top, extra=()):
    """Share (%) per category on each side, over all structures with a value; categories = top on either side."""
    e, h = E[col][E[col] != ""], H[col][H[col] != ""]
    pe, ph = e.value_counts(normalize=True) * 100, h.value_counts(normalize=True) * 100
    tab = pd.concat([pe.rename("exp"), ph.rename("hyp")], axis=1).fillna(0)
    named = tab.drop(index=[x for x in extra if x in tab.index])
    cats = named.max(axis=1).sort_values(ascending=False).index[:top].tolist()
    cats += [x for x in extra if x in tab.index]
    return tab.loc[cats], len(e), len(h), e.value_counts(), h.value_counts()


def cramers_v(ce, ch, cats):
    """2 x k chi-square / Cramer's V on counts, categories outside cats pooled as 'other'."""
    t = pd.concat([ce.rename("e"), ch.rename("h")], axis=1).fillna(0)
    t.index = [i if i in cats else "other" for i in t.index]
    t = t.groupby(level=0).sum().values
    exp_ = t.sum(axis=1, keepdims=True) * t.sum(axis=0, keepdims=True) / t.sum()
    chi2 = ((t - exp_) ** 2 / exp_).sum()
    return float(np.sqrt(chi2 / t.sum()))


def draft_v(ce, ch, top=12):
    """V the draft's way: top-12 categories over both sides pooled, the rest dropped."""
    cats = (ce.add(ch, fill_value=0)).sort_values(ascending=False).index[:top]
    t = pd.concat([ce.reindex(cats).fillna(0), ch.reindex(cats).fillna(0)], axis=1).values
    exp_ = t.sum(axis=1, keepdims=True) * t.sum(axis=0, keepdims=True) / t.sum()
    return float(np.sqrt(((t - exp_) ** 2 / exp_).sum() / t.sum()))


def panel(ax, tab, realised, title, sub, unnamed=None):
    k = len(tab)
    y = np.arange(k).astype(float)
    if unnamed in tab.index:
        y[-1] += 0.5  # small gap before the 'not in RCSR' row
    h = 0.4
    ax.barh(y - h / 2, tab.exp, height=h, color=C_EXP, zorder=3)
    ax.barh(y + h / 2, tab.hyp, height=h, color=C_HYP, zorder=3)
    ax.set_yticks(y)
    ax.set_yticklabels(tab.index, fontsize=7)
    ax.invert_yaxis()
    xmax = tab.values.max() * 1.12
    ax.set_xlim(0, xmax)
    for yi, c in zip(y, tab.index):
        n = int(realised.get(c, 0))
        if n:
            ax.plot(xmax * 0.965, yi, marker="D", color=C_DARK, ms=3.2, clip_on=False, zorder=4)
            ax.text(xmax * 0.995, yi, str(n), va="center", ha="left", fontsize=6.5, color=C_DARK, clip_on=False)
    ax.set_xlabel("% of structures")
    ax.grid(axis="x", color=C_GRID, lw=0.6, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_title(title, loc="left", fontsize=8, weight="bold", pad=11)
    ax.text(0, 1.01, sub, transform=ax.transAxes, fontsize=6.5, color=C_MID, va="bottom")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv-dir", required=True, type=Path, help="folder of the exported tables")
    ap.add_argument("--top", type=int, default=12, help="categories shown per panel (most common on either side)")
    ap.add_argument("--nets-exp", default=STACK / "crystalnets_pilot/nets_exp.csv", type=Path,
                    help="our CrystalNets run on the experimental structures (crystalnets_pilot/run_exp.sh); used if it exists")
    ap.add_argument("--out", default=HERE, type=Path, help="folder for shares_numbers.md")
    ap.add_argument("--identity", type=Path, default=None, help="records with source, refcode, MOFid and experimental flag (default results/repro/fig2_identity/fig2_identity.csv, the earlier graph; release_ext/release_inputs.py writes one from the release)")
    ap.add_argument("--figures", default=HERE.parent / "variants", type=Path, help="folder for the standalone bar chart")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    a.figures.mkdir(parents=True, exist_ok=True)
    E, H, R, info = load(a.csv_dir, a.nets_exp, a.identity)

    tm, nme, nmh, cme, cmh = shares(E, H, "metal", a.top, extra=(MIXED,))
    # nets without an RCSR name are left out of (b): CoRE MOF 2025 does not report them, so only one side would have them
    n_un_e, n_un_h = int(E.net.eq(UNNAMED).sum()), int(H.net.eq(UNNAMED).sum())
    named = lambda d: d.assign(net=d.net.replace(UNNAMED, ""))
    tn, nne, nnh, cne, cnh = shares(named(E), named(H), "net", a.top)
    vm, vn = cramers_v(cme, cmh, tm.index), cramers_v(cne, cnh, tn.index)
    vm_d, vn_d = draft_v(cme, cmh), draft_v(cne, cnh)

    fig, axes = plt.subplots(1, 2, figsize=(style.DOUBLE, 3.9), gridspec_kw=dict(wspace=0.42))  # RSC double column
    panel(axes[0], tm, R.metal.value_counts(), "(a) Metal",
          f"experimental {nme:,} · hypothetical {nmh:,} · Cramér's V {vm:.2f}")
    panel(axes[1], tn, R.net.value_counts(), "(b) Net (CrystalNets, all-node clustering)",
          f"experimental {nne:,} · hypothetical {nnh:,} · Cramér's V {vn:.2f}", unnamed=UNNAMED)
    fig.legend(handles=[Patch(color=C_EXP, label="experimental (one per CSD refcode)"),
                        Patch(color=C_HYP, label="hypothetical (one per database entry)"),
                        Line2D([], [], marker="D", color=C_DARK, ls="", ms=3.2,
                               label="hypotheticals already made (MOFid matches an experimental structure)")],
               loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 0.0), handlelength=1.2, columnspacing=1.2)
    style.save(fig, a.figures, "shares")  # legend in two columns: in one row it made the chart 18.1 cm, over the 17.1 cm column

    n_exp, n_hyp = len(E), len(H)
    by_src = H.reset_index().groupby("source").agg(n=("entry", "size"), with_net=("net", lambda s: (s != "").sum()))
    big = lambda t, side, k=3: ", ".join(f"{c} {t.loc[c, side]:.0f}%" for c in t[side].drop(
        [x for x in (MIXED, UNNAMED) if x in t.index]).sort_values(ascending=False).index[:k])
    lines = ["# Metal and net shares (Figure 5c and Figure S-nets; aggregates only)", "",
             f"Structures: {n_exp:,} experimental (one per exact refcode; QMOF records without a refcode one per record), "
             f"{n_hyp:,} hypothetical (one per source + entry).", "",
             "| | Experimental | Hypothetical |", "|---|---|---|",
             f"| with a metal from the MOFid | {nme:,} | {nmh:,} |",
             f"| with a CrystalNets all-node net that has an RCSR name (panel b) | {nne:,} | {nnh:,} |",
             f"| with a CrystalNets net without an RCSR name (left out) | {n_un_e:,} | {n_un_h:,} |", "",
             "CoRE MOF 2025 leaves the topology blank where CrystalNets finds no RCSR name, so unnamed nets cannot be "
             "counted for its structures; they are left out on both sides.", "",
             "Hypothetical structures with a CrystalNets net, by source:", "", "| Source | Entries | With a net |", "|---|---|---|"]
    lines += [f"| {s} | {r.n:,} | {r.with_net:,} |" for s, r in by_src.iterrows()]
    exp_src = E.net_from[E.net.ne("") & E.net.ne(UNNAMED)].value_counts()
    if info["own"]:
        lines += ["", f"Experimental nets: CoRE MOF 2025's published CrystalNets net where it has one "
                  f"({exp_src.get('CoRE MOF 2025', 0):,} refcodes), otherwise our CrystalNets all-node run on the QMOF and "
                  f"CoRE MOF 2019 structures ({exp_src.get('our run', 0):,} refcodes with a named net; "
                  f"{info['matched']:,} experimental records found among the run's {info['structures']:,} structures; "
                  f"{info['warned']:,} structures left out because CrystalNets flagged their input as disordered or badly connected). "
                  f"Check: where both exist, our run gives CoRE MOF 2025's net for {info['agree']:.0%} of {info['both']:,} refcodes. "
                  "The CoRE MOF 2019 topology columns are not used: they are parsed from the MOFid string.", ""]
    else:
        lines += ["", "Experimental nets come from CoRE MOF 2025 only: the CoRE MOF 2019 topology columns are parsed from "
                  "the MOFid string (MOFid's nets), not CrystalNets. crystalnets_pilot/run_exp.sh adds the rest.", ""]
    lines += [
              "## Cramér's V (0 = same distribution, 1 = completely different)", "",
              "| Panel | V, shown categories + rest pooled | V the draft's way (top 12 pooled, rest dropped) |", "|---|---|---|",
              f"| Metal | {vm:.3f} | {vm_d:.3f} |", f"| Net | {vn:.3f} | {vn_d:.3f} |", "",
              "## Shares (% of structures with a value on that side)", ""]
    for lab, t in (("Metal", tm), ("Net", tn)):
        lines += [f"| {lab} | Experimental | Hypothetical |", "|---|---|---|"]
        lines += [f"| {c} | {r.exp:.1f} | {r.hyp:.1f} |" for c, r in t.iterrows()] + [""]
    lines += ["## Realised hypotheticals (distinct full MOFids)", "",
              f"{len(R)} distinct MOFids, {R.entries.str.count(',').add(1).sum()} hypothetical entries.", "",
              "| Metal | Net | Hypothetical entries |", "|---|---|---|"]
    lines += [f"| {r.metal} | {r.net or 'no net'} | {r.entries} |" for _, r in R.sort_values(["metal", "net"]).iterrows()]
    lines += ["", "## How to read it", "",
              "Each pair of bars is one metal (a) or one net (b). The red bar is the share of real, made MOFs with that "
              "metal or net, the grey bar the share of computer-generated (hypothetical) MOFs. Where the grey bar is much "
              "longer, the generators over-sample that region; where the red bar is longer, chemists make MOFs that the "
              "generators rarely build. The diamonds count hypothetical entries whose MOFid is that of a made MOF.", "",
              "## Caption draft", "",
              f"Composition of experimental and hypothetical MOFs in the knowledge graph, (a) by metal and (b) by net. "
              f"Experimental MOFs are counted once per Cambridge Structural Database (CSD) refcode ({n_exp:,}), "
              f"hypothetical MOFs once per database entry ({n_hyp:,}). Nets are assigned the same way on both sides, with "
              f"CrystalNets and all-node clustering ({nne:,} experimental and {nnh:,} hypothetical structures; experimental "
              f"nets from CoRE MOF 2025{' and our run on the QMOF and CoRE MOF 2019 structures' if info['own'] else ''}; nets without a Reticular Chemistry Structure Resource (RCSR) name left out). Percentages are of all structures with a value; the {a.top} most common categories on "
              f"either side are shown. Hypothetical MOFs concentrate on {big(tm, 'hyp', 2)} and on {big(tn, 'hyp', 2)}, "
              f"whereas experimental MOFs spread over {big(tm, 'exp')} and {big(tn, 'exp')} (Cramér's V {vm:.2f} for metal "
              f"and {vn:.2f} for net). "
              + (f"Of the experimental structures in our run, {info['own_unnamed']:.0%} have a net without an RCSR name, "
                 f"against {n_un_h / max(n_un_h + nnh, 1):.0%} of hypothetical structures. " if info["own"] else "")
              + f"Diamonds: the {R.entries.str.count(',').add(1).sum()} hypothetical entries ({len(R)} distinct MOFids) whose MOFid matches an experimental structure.", ""]
    (a.out / "shares_numbers.md").write_text("\n".join(lines))
    print("\n".join(lines))
    print(f"\nWrote {a.out}/shares_numbers.md and {a.figures}/shares (.pdf, .tiff, .png)")


if __name__ == "__main__":
    main()
