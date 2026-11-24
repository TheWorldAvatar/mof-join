"""Four criteria for a hypothetical worth making, tested around the realised hypotheticals.

Follows realised_hyp.py (run that first: it writes results/realised_hyp/ties.csv and anchors.csv). Anchors = the
experimental refcodes that a hypothetical matches as a structure (exact copy or version). Candidates = every
hypothetical record of every source. 

  C1  The anchor has measured evidence (--c1: EITHER a measured stability OR measured CO2; "both" = the
      strict rule used until then): a measured stability (WS24 water label or MOFSimplify decomposition temperature
      from TGA) AND measured CO2 (NIST isotherms linked to the refcode family through csd_doi_hits.csv). Without both,
      nothing can be said about whether the simulation ranks the anchor sensibly.
  C2  The candidate is a close variant: same nodes and same CrystalNets net as the anchor, and EVERY linker of one
      type replaced by one other linker (anchor linkers minus candidate linkers = exactly one type, and the reverse),
      or decision, PART of them (one linker type added to the anchor's: mixed-linker
      variants; column replacement = all / part; --no-partial restores the old rule);
      ordered mixed-linker patterns do not count. --isoreticular (version B) keeps
      the net and lets the NODE change too: kinds 'node replaced' (same linkers, other nodes, e.g. a Cr-O chain for
      the V-O chain) and 'both replaced' (other nodes and one of the linker patterns), each counted apart. Those rows
      go to candidates_isoreticular.csv and their own tables, so candidates.csv and the linker-route counts stay as
      before. Chemistry from MOFid SMILES (components with a metal
      or without carbon = node parts, the rest = linkers); ARC-MOF DB1 entries have no MOFid, so for them the name is
      read instead (<framework>-<linker>_NoN: same framework, one linker token, different from the anchor's).
      C2 near: where both sit in the ARC-MOF descriptor space, the candidate is among the anchor's k nearest under the
      block weighting of the map (--near-spaces block, the paper's rule; --near-spaces all = under all
      three weightings, block, plain, rank, as before, reproduces the earlier numbers). Reported separately, so chemistry
      and distance can be read apart.
  C3  Clearly higher simulated CO2 uptake than the anchor, from the same source and method: ARC-MOF post-combustion
      uptake (CO2/N2 15:85, 298 K) or Boyd-Woo binary CO2 uptake at 0.15 bar, 298 K. Clearly = at least --ratio times
      the anchor AND at least --gain mmol/g more.
  C4  Not already made: (a) no structure match to any experimental structure in the near check; (b) where the
      candidate has MOFid SMILES, no experimental record with the same nodes + linkers + net (fail), and same nodes +
      linkers on another net is flagged. Experimental MOFids exist for CoRE MOF 2019, CoRE MOF 2025 and QMOF only (not
      the CSD MOF Collection), so a pass means 'not found among these', not 'never made'.

SMILES are compared as strings (all from MOFid / openbabel canonical output); RDKit is used to canonicalise if it is
installed, and the summary says which.

Run:
  cd ../mof-descriptors   # the folder that holds data/full (ARC-MOF descriptors)
  ~/.venvs/mof-descriptors/bin/python ../local-stack/realised_hyp/recommend.py --stack ../local-stack

Writes <stack>/results/realised_hyp/: criteria.md (summary), nearest_k.csv (the k nearest ARC-MOF structures of
every anchor in the block-weighted space, with uptake, pores and whether they are linker variants; for the use-case
figure), anchor_records.csv (the other ARC-MOF records of each anchor framework and how far they lie from its main
record: the version spread), candidates.csv (every candidate with C2 chemistry, measured from the record of its own
generator: column ref_record,
one column per criterion), anchors_evidence.csv (C1 per anchor); with --isoreticular also candidates_isoreticular.csv.
Version A, the neighbourhood screen (for comparison with the four criteria): neighbourhood.csv sorts every one of the k
nearest structures of every anchor (block weighting, whatever its chemistry) into a kind (same chemistry, linker replaced,
node replaced, both replaced, other net, other chemistry, no MOFid) and tests C3 alone; neighbourhood_shortlist.csv lists the ones that
pass C3 and are not made, for csd_not_made.py --set neighbourhood; neighbourhood.md compares the two routes.
"""
import argparse, ast, csv, glob, re, time
from pathlib import Path

import numpy as np, pandas as pd


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--stack", default="../local-stack"); ap.add_argument("--data", default="data/full")
ap.add_argument("--csv-dir", default=""); ap.add_argument("--k", type=int, default=100, help="the k nearest count as near (C2 near, nearest_k.csv, figure window); 50 in the earlier version")
ap.add_argument("--no-near", action="store_true", help="skip the descriptor step (testing)")
ap.add_argument("--ratio", type=float, default=1.5); ap.add_argument("--gain", type=float, default=0.5)
ap.add_argument("--min-df", type=float, default=3.3, help="C3 also needs a largest free sphere of at least this (A): CO2 kinetic diameter")
ap.add_argument("--no-partial", action="store_true", help="C2 chemistry: only full replacement of a linker type (old rule)")
ap.add_argument("--one-linker", action="store_true", help="C2 chemistry: the earlier rule, the anchor's linker replaced by ONE other linker "
                "(mixed-linker frameworks with two or more new linkers on the same node and net were then 'other chemistry')")
ap.add_argument("--mofid-extra", default="", help="CSV from mofid_window.py (entry, smiles_nodes, smiles_linkers, status) that fills "
                "missing ARC-MOF chemistry; default results/realised_hyp/mofid_window.csv when it exists, '-' = none")
ap.add_argument("--isoreticular", action="store_true", help="C2 version B: same net, and the node swapped or node and linker "
                "both replaced, each kind counted apart (candidates_isoreticular.csv); without it only the linker route, as before")
ap.add_argument("--c1", choices=["either", "both", "co2", "stability"], default="either",
                help="C1 rule: measured stability OR measured CO2 (default), both (strict, the earlier rule), one of them")
ap.add_argument("--out", default="", help="output folder (default <stack>/results/realised_hyp); a separate folder keeps a run on other tables apart")
ap.add_argument("--mofid", default="", help="MOFid strings in the records_export.csv shape (default <stack>/results/repro/hyp_identity/records_export.csv)")
ap.add_argument("--nist", default="", help="NIST CO2 uptake per isotherm (default <stack>/results/nist/co2_uptake_per_isotherm.csv); a file with a 'families' column (the release's links, nist/co2_check.py --in-dir) links isotherms to anchors by those refcode families")
ap.add_argument("--near-spaces", choices=["all", "block"], default="block",
                help="C2 near: among the k nearest under the block weighting of the map (default, the paper\'s rule) "
                     "or under all three weightings (the earlier rule); rank columns are written either way")
a = ap.parse_args()
S = Path(a.stack); B = Path(a.csv_dir) if a.csv_dir else S / "results" / "inputs_2026-10-27"
OUT = Path(a.out) if a.out else S / "results" / "realised_hyp"
assert "Final_data_used" not in str(B), "use the exported tables, not the provider folder"
csv.field_size_limit(10 ** 9)
t0 = time.time(); log = lambda s: print(f"[{time.time() - t0:6.0f} s] {s}", flush=True)
EXP_SOURCES = {"CoRE MOF 2019", "CoRE MOF 2025", "CSD MOF Collection"}
REF = re.compile(r"^([A-Za-z]{6})([0-9]{2})?(?=_|$|\.)")
METALS = set("Li Be Na Mg Al K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Cs Ba La Ce Pr "
             "Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Th U Np Pu Am Ge Sb".split())
try:
    from rdkit import Chem, RDLogger
    RDLogger.DisableLog("rdApp.*")
    def canon(s):
        m = Chem.MolFromSmiles(s, sanitize=False)
        return Chem.MolToSmiles(m) if m is not None else s
    CANON = "RDKit canonical SMILES"
except ImportError:
    canon = lambda s: s
    CANON = "MOFid SMILES compared as strings (RDKit not installed)"


def is_exp(source, entry, flag=False):
    return source in EXP_SOURCES or (source.startswith("ARC") and entry.startswith(("DB12-", "DB14-"))) or bool(flag)


def split_smiles(s):
    """MOFid SMILES part -> (frozenset nodes, frozenset linkers); None when empty."""
    s = (s or "").split(" MOFid")[0].strip()
    if not s:
        return None
    nodes, links = set(), set()
    for c in s.split("."):
        if not c:
            continue
        atoms = set(re.findall(r"\[([A-Z][a-z]?)", c)) | set(re.findall(r"(?<![A-Za-z\[])(Cl|Br|[BCNOFPSI])", c))
        (nodes if (atoms & METALS) or "C" not in atoms and "c" not in c else links).add(canon(c))
    return frozenset(nodes), frozenset(links)


def smarts_h(smi):
    """SMARTS for the CSD substructure search (csd_not_made.py): every bond to an oxygen as 'any bond' so acid, anion and
    metal-bound forms (and nitro/sulfonate writings) match; H counts on the substituent (non-ring, non-carboxylate) atoms so a methyl matches only a
    methyl and not, say, a carboxylate carbon; ring atoms stay open to further substitution. None without RDKit."""
    try:
        from rdkit import Chem
        from rdkit.Chem import rdqueries
    except ImportError:
        return None
    m = Chem.MolFromSmiles(smi)
    if m is None:
        return None
    carb = set()
    for match in m.GetSubstructMatches(Chem.MolFromSmarts("[#6](~[#8])~[#8]")):
        carb |= set(match)
    rw = Chem.RWMol(m)
    for at in m.GetAtoms():
        i = at.GetIdx()
        q = rdqueries.AtomNumEqualsQueryAtom(at.GetAtomicNum())
        if i not in carb and not at.IsInRing() and at.GetTotalNumHs() > 0:
            q.ExpandQuery(rdqueries.HCountEqualsQueryAtom(at.GetTotalNumHs()))
        rw.ReplaceAtom(i, q)
    anyb = Chem.MolFromSmarts("*~*").GetBondWithIdx(0)
    ox = {at.GetIdx() for at in m.GetAtoms() if at.GetAtomicNum() == 8}   # from the original molecule (query atoms report 0)
    for b in list(rw.GetBonds()):                      # every bond to an oxygen as 'any bond': carboxylate, nitro, sulfonate,
        if b.GetBeginAtomIdx() in ox or b.GetEndAtomIdx() in ox:        # hydroxy in acid, anion or bound form
            rw.ReplaceBond(b.GetIdx(), anyb)
    return Chem.MolToSmarts(rw).replace("&", "")


def metals_of(text):
    """Metal element symbols in a SMILES string or a DB1 framework token (Uio66Zr, MIL47V, Cu2O8N2)."""
    return ",".join(sorted({m for m in re.findall(r"[A-Z][a-z]?", text) if m in METALS}))


def db1_parse(entry):
    """DB1-<framework>-<linker>[-<linker>]_NoN -> (framework, frozenset of linker tokens without the _A/_B suffix)."""
    m = re.match(r"^DB1-([^-]+)-(.+?)_No\d+$", entry)
    if not m:
        return None
    return m.group(1), frozenset(re.sub(r"_[A-Z]$", "", t) for t in m.group(2).split("-"))


# ------------------------------------------------------------ chemistry and nets for every record
R = pd.read_csv(S / "results/identity/records.csv", dtype=str, keep_default_na=False, usecols=["source", "entry", "experimental", "net"])
R["exp"] = [is_exp(s, e, f == "True") for s, e, f in zip(R.source, R.entry, R.experimental)]
net = dict(zip(zip(R.source, R.entry), R.net))
expf = dict(zip(zip(R.source, R.entry), R.exp))
chem = {}
for r in csv.DictReader(open(Path(a.mofid) if a.mofid else S / "results/repro/hyp_identity/records_export.csv", newline="")):
    k = (r["source"], r["rec"].rsplit("/", 1)[-1]); x = split_smiles(r["mofid"])
    if x and x[1]:
        chem[k] = x
        expf.setdefault(k, r["exp"] == "1")
arc = pd.read_csv(B / "arc_mof_exp_final.csv", low_memory=False)
for n, sn, sl in zip(arc.Name, arc.smiles_nodes.fillna(""), arc.smiles_linkers.fillna("")):
    k = ("ARC_MOF 2025", n)
    if k not in chem and sl:
        chem[k] = split_smiles(sn.replace(",", ".") + "." + sl.replace(",", "."))
extra = Path(a.mofid_extra) if a.mofid_extra and a.mofid_extra != "-" else OUT / "mofid_window.csv"
if a.mofid_extra != "-" and extra.exists():                   # MOFid run by us for structures near the anchors (mofid_window.py)
    n_extra = 0
    for r in csv.DictReader(open(extra, newline="")):
        k = ("ARC_MOF 2025", r["entry"])
        if k not in chem and r.get("status", "").startswith("ok") and r.get("smiles_linkers"):
            sm = r.get("smiles") or ""                             # the whole MOFid SMILES, "."-joined (nodes and linkers)
            if not sm:                                             # older files: node and linker lists (repr or "."-joined)
                import ast
                parts = []
                for v in (r["smiles_nodes"], r["smiles_linkers"]):
                    parts += list(ast.literal_eval(v)) if v.strip().startswith("[") and v.strip().endswith("]") and "'" in v else v.replace(",", ".").split(".")
                sm = ".".join(t for t in parts if t)
            x = split_smiles(sm)
            if x and x[1]:
                chem[k] = x; n_extra += 1
    log(f"chemistry added from {extra.name} (our MOFid run on structures near the anchors): {n_extra:,} records")
q = pd.read_csv(B / "qmoffinal.csv", low_memory=False, usecols=["qmof_id", "name", "info.mofid.smiles", "info.synthesized"])
for qid, s in zip(q.qmof_id, q["info.mofid.smiles"].fillna("")):
    k = ("QMOF_2025", qid)
    if k not in chem and s:
        x = split_smiles(s)
        if x and x[1]:
            chem[k] = x
log(f"chemistry from MOFid SMILES for {len(chem):,} records ({CANON}); nets for {sum(v != '' for v in net.values()):,}")

# experimental keys for C4(b)
exp_full, exp_nl = set(), set()
for k, (nd, lk) in chem.items():
    if expf.get(k) or is_exp(*k):
        exp_nl.add((nd, lk))
        if net.get(k):
            exp_full.add((nd, lk, net[k]))
log(f"experimental records with MOFid chemistry: {len(exp_nl):,} distinct nodes+linkers, {len(exp_full):,} with a net")

# C4(a): any structure match to an experimental structure
matched_exp = set()
for f in sorted(glob.glob(str(S / "results/identity/near_check/pairs_[0-9][0-9][0-9]_checked.csv"))):
    for r in csv.DictReader(open(f, newline="")):
        if r.get("verdict") != "same":
            continue
        A_, B_ = (r["source_a"], r["entry_a"]), (r["source_b"], r["entry_b"])
        ea, eb = expf.get(A_, is_exp(*A_)), expf.get(B_, is_exp(*B_))
        if ea != eb:
            matched_exp.add(A_ if eb else B_)

# ------------------------------------------------------------ anchors
T = pd.read_csv(OUT / "ties.csv", dtype=str, keep_default_na=False)
T = T[T.tie.isin(["exact copy", "version"])]
Apos = pd.read_csv(OUT / "anchors.csv", dtype=str, keep_default_na=False)
anchors = []
for ref, g in T.groupby("refcode"):
    ch, nt, d1 = None, "", None
    for r in g.itertuples():
        for k in [(r.source, r.entry), (r.partner_source, r.partner_entry)]:
            if ch is None and k in chem:
                ch = chem[k]
            if not nt and net.get(k):
                nt = net[k]
            if d1 is None and k[1].startswith("DB1-"):
                d1 = db1_parse(k[1])
    pos = Apos[Apos.refcode == ref].pos.str.split(";").explode().unique().tolist() if (Apos.refcode == ref).any() else []
    anchors.append(dict(refcode=ref, family=ref[:6], hyps="; ".join(g.source.str[:8] + ":" + g.entry), chem=ch, net=nt,
                        db1=d1, pos=[p for p in pos if p], ties=", ".join(sorted(set(g.tie)))))
log(f"{len(anchors)} anchors (refcodes); with MOFid chemistry {sum(x['chem'] is not None for x in anchors)}, "
    f"with a net {sum(bool(x['net']) for x in anchors)}, with a DB1 name {sum(x['db1'] is not None for x in anchors)}")

# ------------------------------------------------------------ C1: measured evidence per anchor family
ws = pd.read_csv(B / "labels_WS24s_edited.csv", usecols=["refcode", "Burtch label"], dtype=str).dropna()
ws["fam"] = ws.refcode.str.strip().str.upper().str[:6]
td = pd.read_csv(B / "full_TSD_data_edited.csv", usecols=["refcode", "assigned_T_decomp (°C)"]).dropna()
td["fam"] = td.refcode.astype(str).str.upper().str[:6]
hits = pd.read_csv(S / "results/nist/csd_doi_hits.csv", dtype=str, keep_default_na=False)
iso = pd.read_csv(Path(a.nist) if a.nist else S / "results/nist/co2_uptake_per_isotherm.csv")
REL_LINKS = "families" in iso   # release: each isotherm carries the refcode families of the frameworks curve_links gives it
fam_iso = {}
if REL_LINKS:
    for i, fs in zip(iso.index, iso.families.fillna("").astype(str)):
        for fm in fs.split(";"):
            if fm:
                fam_iso.setdefault(fm.strip().upper(), []).append(i)
norm = lambda t: re.sub(r"[^a-z0-9]", "", str(t).lower().replace("catena-", ""))
iso["fw_key"] = iso.framework.map(lambda t: norm(t) if isinstance(t, str) else "")
c25n = pd.read_csv(B / "CR_CoRE_MOF_2025_merged_output2.csv", usecols=["csd_refcode", "name"], dtype=str, low_memory=False).dropna()
wsn = pd.read_csv(B / "labels_WS24s_edited.csv", usecols=["refcode", "common name"], dtype=str).dropna()
fam_names = {}
for rc, nm in list(zip(c25n.csd_refcode, c25n.name)) + list(zip(wsn.refcode, wsn["common name"])):
    if nm.strip() not in ("-", "", "nan"):
        fam_names.setdefault(rc.strip().upper()[:6], set()).add(nm.strip())
ev = []
# C1 per framework of the joined database: the evidence of every experimental entry in the anchor's release framework
_M = pd.read_csv(Path(a.mofid).parent / "mofid_entries.csv", usecols=["refcode", "framework_id"], dtype=str, keep_default_na=False)
_M = _M[(_M.refcode != "") & (_M.framework_id != "")]
_fw = _M.groupby(_M.refcode.str.upper()).framework_id.agg(set)
_fams = _M.groupby("framework_id").refcode.agg(lambda s: {r.upper()[:6] for r in s})
for x in anchors:
    f = x["family"]
    F = set().union(*[_fams.get(w, set()) for w in _fw.get(x["refcode"].upper(), set())]) | {f}
    w = ws[ws.fam.isin(F)]["Burtch label"].tolist(); t = td[td.fam.isin(F)]["assigned_T_decomp (°C)"].round().astype(int).tolist()
    h = hits[hits.family.str.upper().isin(F)]; mats = set(h.material)
    keys = {norm(m) for g in F for m in fam_names.get(g, set())} - {""}
    if REL_LINKS:   # the isotherms the release links to a framework holding this refcode family
        I = iso.loc[sorted({i for g in F for i in fam_iso.get(g, [])})]; mats = set(I.material.astype(str))
        route = "release link" if len(I) else ""
    else:
        I = iso[iso.material.isin(mats) | iso.fw_key.isin(keys)]
        route = "; ".join(sorted(set(h.status) | ({"name: " + ", ".join(sorted(set(I[I.fw_key.isin(keys)].framework)))} if I.fw_key.isin(keys).any() else set())))
    ev.append(dict(refcode=x["refcode"], water_label=";".join(sorted(set(w))), measured_Td_C=";".join(map(str, sorted(set(t)))),
                   names="; ".join(sorted(set().union(*[fam_names.get(g, set()) for g in F]))), nist_materials="; ".join(sorted(mats)), nist_link_status=route,
                   nist_isotherms=len(I), nist_papers=I.paper_doi.nunique(),
                   nist_q015_median=round(float(I["q_0.15bar"].median()), 2) if I["q_0.15bar"].notna().any() else np.nan))
E = pd.DataFrame(ev)
E["C1_stability"] = (E.water_label != "") | (E.measured_Td_C != "")
E["C1_co2"] = E.nist_isotherms > 0
E["C1_strict"] = E.C1_stability & E.C1_co2
E["C1"] = {"either": E.C1_stability | E.C1_co2, "both": E.C1_strict, "co2": E.C1_co2, "stability": E.C1_stability}[a.c1]
E["C1_rule"] = a.c1
E.to_csv(OUT / "anchors_evidence.csv", index=False)

# ------------------------------------------------------------ C2 chemistry: candidates from every source
cands = []
hyp_keys = [k for k in set(chem) | {k for k in net if k[1].startswith("DB1-")} if not (expf.get(k) or is_exp(*k))]
db1_keys = [k for k in hyp_keys if k[0].startswith("ARC") and k[1].startswith("DB1-")]
def linker_change(lk, cl):
    """The anchor's linker set lk -> the candidate's cl: (replaced, by, replacement) when it is one of the C2 patterns, else None.
    all = every linker of one type replaced; part = one linker type added (mixed-linker variant); mixed = two or more new
    linkers for the anchor's one type. Same linkers -> None (that is 'same chemistry' or a node swap)."""
    gone, new = lk - cl, cl - lk
    if len(gone) == 1 and len(new) == 1:
        return "; ".join(gone), "; ".join(new), "all"
    if not a.no_partial and len(gone) == 0 and len(new) == 1:
        return "; ".join(lk), "; ".join(new), "part"
    if not a.one_linker and len(lk) == 1 and len(new) >= 2 and len(gone) <= 1:
        return "; ".join(lk), "; ".join(sorted(new)), "all" if gone else "part"
    return None


for x in anchors:
    if x["chem"] is not None and x["net"]:
        nd, lk = x["chem"]
        for k in hyp_keys:
            c = chem.get(k)
            if c is None or net.get(k) != x["net"]:
                continue                                        # a variant keeps the anchor's net (isoreticular)
            same_node = c[0] == nd
            ch = linker_change(lk, c[1]) if c[1] != lk else None
            if same_node and ch:                                # linker replaced (the current rule)
                kind, rep, by, how = "linker replaced", ch[0], ch[1], ch[2]
            elif a.isoreticular and not same_node and c[1] == lk:        # node swapped, linkers kept
                kind, rep, by, how = "node replaced", "; ".join(sorted(nd)), "; ".join(sorted(c[0])), "node"
            elif a.isoreticular and not same_node and ch:                # both changed, same net
                kind, rep, by, how = "both replaced", ch[0] + " | " + "; ".join(sorted(nd)), ch[1] + " | " + "; ".join(sorted(c[0])), ch[2]
            else:
                continue
            cands.append(dict(refcode=x["refcode"], source=k[0], entry=k[1], route="MOFid", metals=metals_of(" ".join(c[0])),
                              replaced=rep, by=by, replacement=how, c2_kind=kind, chem_key=(c[0], c[1], net[k]),
                              csd_linker="; ".join(sorted(lk)) if kind == "node replaced" else ch[1]))
        # the DB1 name route below has no node variants: the framework token carries the metal (MIL47V)
    if x["db1"] is not None:
        fw, toks = x["db1"]; main = sorted(toks)[0] if len(toks) == 1 else ("BDC" if "BDC" in toks else None)
        for k in db1_keys:
            if k in chem:                                           # chemistry known from MOFid: the name route is not used
                continue
            p = db1_parse(k[1])
            if p and p[0] == fw and len(p[1]) == 1 and main and main not in p[1]:
                cands.append(dict(refcode=x["refcode"], source=k[0], entry=k[1], route="DB1 name", metals=metals_of(fw), replaced=main,
                                  by=next(iter(p[1])), replacement="all", chem_key=None))
            elif not a.no_partial and p and p[0] == fw and len(p[1]) == 2 and main and main in p[1]:   # mixed linkers: part replaced
                cands.append(dict(refcode=x["refcode"], source=k[0], entry=k[1], route="DB1 name", metals=metals_of(fw), replaced=main,
                                  by=next(iter(p[1] - {main})), replacement="part", chem_key=None))
C = pd.DataFrame(cands).drop_duplicates(["refcode", "source", "entry"]) if cands else pd.DataFrame(
    columns=["refcode", "source", "entry", "route", "metals", "replaced", "by", "replacement", "c2_kind", "chem_key", "csd_linker"])
C["c2_kind"] = C.c2_kind.fillna("linker replaced"); C["csd_linker"] = C.csd_linker.fillna(C["by"])   # DB1 name rows
# the realised hypotheticals themselves are not candidates
own = set(zip(T.source, T.entry))
C = C[[k not in own for k in zip(C.source, C.entry)]].reset_index(drop=True)
# csd_linker = what csd_not_made.py searches together with the candidate's metals: the new linker(s), or for a node swap the
# kept linker(s) (the new metal with the anchor's linker)
NODE = C.c2_kind != "linker replaced"
if a.isoreticular:
    log(f"C2 isoreticular kinds: node replaced {int((C.c2_kind == 'node replaced').sum()):,}, both replaced {int((C.c2_kind == 'both replaced').sum()):,} "
        f"candidates around {C[NODE].refcode.nunique()} anchors (own file and tables)")
C_lk = C[~NODE]
log(f"C2 chemistry: {len(C_lk):,} candidates around {C_lk.refcode.nunique()} anchors "
    f"(every linker of one type replaced {int((C_lk.replacement == 'all').sum()):,}, part of them {int((C_lk.replacement == 'part').sum()):,}; "
    f"mixed linkers, two or more new linkers: {int(C_lk.by.astype(str).str.contains('; ').sum()):,})")
log(f"C2 chemistry routes: MOFid {int((C_lk.route == 'MOFid').sum()):,}, DB1 entry names (no MOFid for the entry) {int((C_lk.route == 'DB1 name').sum()):,}")
del C_lk

# ------------------------------------------------------------ C2 near: three weightings in the ARC-MOF database space
spaces = ["block", "plain", "rank"]
if a.no_near:
    for sname in spaces:
        C[f"rank_{sname}"] = np.nan
    C["dist_block"] = C["cutk_block"] = np.nan; C["ref_record"] = None; main_of = {}
else:
    from sklearn.preprocessing import StandardScaler
    names = np.array([l.strip() for l in open(f"{a.data}/racs_names.txt")]); cols = [l.strip() for l in open(f"{a.data}/racs_columns.txt")]
    keep = [i for i, c in enumerate(cols) if re.match(r"^(f|mc|D_mc|lc|D_lc|func|D_func)-", c)]
    Xr = np.nan_to_num(np.load(f"{a.data}/racs.npy", mmap_mode="r")[:, keep].astype(np.float32))
    gcols = ["Density", "gASA", "vASA", "AVAf", "POAVAf", "Di", "Df", "Dif"]
    G = pd.read_csv(f"{a.data}/geometry.csv.gz", low_memory=False).drop_duplicates("entry").set_index("entry")
    Xg = G.reindex(names)[gcols].to_numpy(np.float32)
    ok = np.isfinite(Xg).all(1) & pd.Index(names).isin(arc.Name)
    names, Xr, Xg = names[ok], Xr[ok], Xg[ok]; Xr = Xr[:, Xr.std(0) > 0]
    idx = {n: i for i, n in enumerate(names)}
    zs = lambda X: StandardScaler().fit_transform(X).astype(np.float32)
    rk = lambda X: ((pd.DataFrame(X).rank(pct=True).to_numpy() - 0.5) * np.sqrt(12)).astype(np.float32)
    blk = lambda X: X / np.sqrt(X.shape[1])
    spaces = {"block": np.hstack([blk(zs(Xr)), blk(zs(Xg))]), "plain": np.hstack([zs(Xr), zs(Xg)]),
              "rank": np.hstack([blk(rk(Xr)), blk(rk(Xg))])}
    del Xr
    sqs = {s: (X * X).sum(1) for s, X in spaces.items()}
    rank_cols = {s: np.full(len(C), np.nan) for s in spaces}
    dist_col, cut_col = np.full(len(C), np.nan), np.full(len(C), np.nan)   # block space only: distance, k-th-neighbour distance
    ref_col = np.full(len(C), None, dtype=object)                           # the record each variant is measured from
    nearest, spread, main_of = [], [], {}
    # Reference records: a framework has several ARC-MOF records (experimental DB12 clean / freeONLY,
    # the generator's own versions). Each variant is measured from the record of ITS generator (same DBn prefix), else
    # from the experimental record, else from the anchor's main record; a barycentre would hide the spread between the
    # records, which is reported instead (anchor_records.csv). The k nearest (nearest_k.csv) are taken from the main record.
    fam_exp = {}
    for n in names:
        m_ = re.match(r"^DB1[24]-([A-Z]{6})", n)
        if m_:
            fam_exp.setdefault(m_.group(1), []).append(n)
    dbp = lambda n: n.split("-", 1)[0]
    for x in anchors:
        recs = [p for p in x["pos"] if p in idx] + [n for n in sorted(fam_exp.get(x["family"], [])) if n in idx and n not in x["pos"]]
        sel = np.flatnonzero((C.refcode == x["refcode"]).to_numpy())
        if not recs or not len(sel):
            continue
        by_db = {}
        for n in recs:
            by_db.setdefault(dbp(n), n)                      # first record per generator (the anchor's own positions first)
        main = recs[0]; main_of[x["refcode"]] = main
        refs = {}
        for i in sel:
            r_ = by_db.get(dbp(C.entry[i])) if C.source[i].startswith("ARC") else None
            refs[i] = r_ or by_db.get("DB12") or by_db.get("DB14") or main; ref_col[i] = refs[i]
        for s, X in spaces.items():
            cache = {}
            for r_ in set(refs.values()) | {main}:
                qv = X[idx[r_]]; d2 = np.maximum((qv * qv).sum() + sqs[s] - 2 * (X @ qv), 0); d2[idx[r_]] = np.inf
                order = np.argsort(d2); rnk = np.empty(len(d2), int); rnk[order] = np.arange(1, len(d2) + 1)
                cache[r_] = (d2, order, rnk)
            if s == "block":
                d2, order, rnk = cache[main]
                nearest += [dict(refcode=x["refcode"], ref_record=main, neighbour=names[j], rank=int(r_ + 1),
                                 dist_block=float(np.sqrt(d2[j]))) for r_, j in enumerate(order[:a.k])]
                spread += [dict(refcode=x["refcode"], main_record=main, record=n, generator=dbp(n), rank_from_main=int(rnk[idx[n]]),
                                dist_block=float(np.sqrt(d2[idx[n]]))) for n in recs if n != main]
            for i in sel:
                j = idx.get(C.entry[i]) if C.source[i].startswith("ARC") else None
                if j is not None:
                    d2, order, rnk = cache[refs[i]]
                    rank_cols[s][i] = rnk[j]
                    if s == "block":
                        dist_col[i] = np.sqrt(d2[j]); cut_col[i] = np.sqrt(d2[order[a.k - 1]])
            del cache
    for s in spaces:
        C[f"rank_{s}"] = rank_cols[s]
    C["ref_record"] = ref_col
    pd.DataFrame(spread).to_csv(OUT / "anchor_records.csv", index=False)   # how far a framework's own records lie apart
    C["dist_block"], C["cutk_block"] = dist_col, cut_col      # Euclidean distance from the anchor (block weighting) and the
                                                              # distance of its k-th neighbour (the C2 near cut-off), for the figure
placed = C[[f"rank_{s}" for s in spaces]].notna().all(axis=1)
near_spaces = spaces if a.near_spaces == "all" else ["block"]
C["C2_near"] = np.where(placed, (C[[f"rank_{s}" for s in near_spaces]] <= a.k).all(axis=1), None)
log("C2 near done")

# ------------------------------------------------------------ C3: simulated uptake, same source and method
arc_g = arc.drop_duplicates("Name").set_index("Name")
arc_u = pd.to_numeric(arc_g["post_combustion_vsa_mmol_g_uptake"], errors="coerce")
# pores open to CO2: largest free sphere (Zeo++ Df) of at least 3.3 A, the kinetic diameter of CO2. GCMC fills pockets
# a molecule cannot reach: the 5 UiO-66 variants that passed C3 in an earlier run all had Df 1.9-3.2 A (and ASA 0). ASA is not
# used for the test because ARC-MOF's accessible surface is for an N2-sized probe (3.72 A), larger than CO2.
arc_df = pd.to_numeric(arc_g["Df"], errors="coerce"); arc_open = arc_df >= a.min_df
bw = pd.read_csv(B / "tobassco_final.csv", usecols=["MOFname", "CO2_binary_uptake_P0.15bar_T298K [mmol/g]",
                                                     "surface_area [m^2/g]", "largest_free_sphere_diameter [A]"], low_memory=False)
bw = bw.drop_duplicates("MOFname").set_index("MOFname")
bw_u = pd.to_numeric(bw["CO2_binary_uptake_P0.15bar_T298K [mmol/g]"], errors="coerce")
bw_df = pd.to_numeric(bw["largest_free_sphere_diameter [A]"], errors="coerce"); bw_open = bw_df >= a.min_df
anc_arc = {x["refcode"]: np.nanmean(arc_u.reindex(x["pos"]).to_numpy(float)) if x["pos"] else np.nan for x in anchors}
anc_bw = {}
for x in anchors:
    v = [bw_u.get(e.split(":", 1)[1]) for e in x["hyps"].split("; ") if e.startswith("Boyd-Wo")]
    v = [u for u in v if u is not None and np.isfinite(u)]
    anc_bw[x["refcode"]] = float(np.mean(v)) if v else np.nan
anc_df = {x["refcode"]: np.nanmean(arc_df.reindex(x["pos"]).to_numpy(float)) if x["pos"] else np.nan for x in anchors}
cu, au, meth, op, dfc, dfa = [], [], [], [], [], []
for r in C.itertuples():
    if r.source.startswith("ARC"):
        ref = r.ref_record if isinstance(r.ref_record, str) else None      # the generator-matched reference record
        cu.append(arc_u.get(r.entry, np.nan)); au.append(arc_u.get(ref, np.nan) if ref else anc_arc[r.refcode]); meth.append("ARC-MOF post-combustion uptake")
        op.append(arc_open.get(r.entry, None)); dfc.append(arc_df.get(r.entry, np.nan)); dfa.append(arc_df.get(ref, np.nan) if ref else anc_df[r.refcode])
    elif r.source == "Boyd-Woo":
        cu.append(bw_u.get(r.entry, np.nan)); au.append(anc_bw[r.refcode]); meth.append("Boyd-Woo binary CO2 0.15 bar")
        op.append(bw_open.get(r.entry, None)); dfc.append(bw_df.get(r.entry, np.nan)); dfa.append(anc_df[r.refcode])
    else:
        cu.append(np.nan); au.append(np.nan); meth.append("no simulated CO2"); op.append(None); dfc.append(np.nan); dfa.append(np.nan)
C["co2_candidate"], C["co2_anchor"], C["co2_method"], C["pores_open"] = cu, au, meth, op
C["df_candidate"], C["df_anchor"] = dfc, dfa          # largest free sphere (A) of the candidate and of the anchor's ARC-MOF record
comp = C.co2_candidate.notna() & C.co2_anchor.notna()
higher = (C.co2_candidate >= a.ratio * C.co2_anchor) & (C.co2_candidate - C.co2_anchor >= a.gain)
C["C3_uptake_only"] = np.where(comp, higher, None)
C["C3"] = np.where(comp, higher & C.pores_open.map(lambda v: bool(v) if v is not None else False), None)
log(f"C3: {int(pd.Series(C.C3_uptake_only).fillna(False).astype(bool).sum())} clearly higher; of these "
    f"{int((pd.Series(C.C3_uptake_only).fillna(False).astype(bool) & ~C.pores_open.fillna(False).astype(bool)).sum())} have no pore open to CO2 "
    f"(largest free sphere < {a.min_df} A) and fail C3")

# ------------------------------------------------------------ C4: not already made
C["C4a_no_structure_match"] = [(s, e) not in matched_exp for s, e in zip(C.source, C.entry)]
c4b, flag = [], []
for k in C.chem_key:
    if k is None:
        c4b.append(None); flag.append("")
    else:
        c4b.append(k not in exp_full); flag.append("same nodes+linkers made on another net" if (k[0], k[1]) in exp_nl and k not in exp_full else "")
C["C4b_chemistry_not_in_exp"] = c4b; C["C4_flag"] = flag
C["C4_open"] = C.C4a_no_structure_match & C.C4b_chemistry_not_in_exp.map(lambda v: True if v is None else bool(v))
# with a CSD licence: csd_not_made.py writes results/realised_hyp/csd_check.csv (counts only are read here)
cc = OUT / "csd_check.csv"
if cc.exists():
    K = pd.read_csv(cc, dtype={"metals": str, "linker": str}, keep_default_na=False)
    K = K[K.status == "searched"].drop_duplicates(["metals", "linker"]).set_index(["metals", "linker"]).csd_hits
    K = pd.to_numeric(K, errors="coerce")   # the column also holds '' for unsearchable rows, so it is read as text
    C["csd_hits"] = [K.get((m, l), np.nan) for m, l in zip(C.metals, C.csd_linker)]
    C["C4"] = np.where(C.csd_hits.notna(), C.csd_hits == 0, None)
    C4_ROUTE = "CSD search (csd_not_made.py): no CSD entry with the node metal(s) and the new linker"
else:
    C["csd_hits"] = np.nan; C["C4"] = C.C4_open
    C4_ROUTE = "open data only (no CSD licence step run): no structure match and no MOFid match among CoRE MOF / QMOF"
C = C.merge(E[["refcode", "C1"]], on="refcode", how="left")
C["all_four"] = C.C1.fillna(False).astype(bool) & (C.C2_near == True) & (C.C3 == True) & (C.C4 == True)
def by_smarts(b):                                            # CSD query for csd_not_made.py (H counts on the substituents);
    if not isinstance(b, str) or re.fullmatch(r"[A-Za-z0-9]+", b):   # mixed linkers: one SMARTS per linker, ";"-joined (all must occur)
        return ""
    parts = [smarts_h(p) for p in b.split("; ")]
    return "" if any(p is None for p in parts) else ";".join(parts)
C["by_smarts"] = [by_smarts(b) for b in C["csd_linker"]]
NODE = (C.c2_kind != "linker replaced").to_numpy()
if a.isoreticular:
    C[NODE].drop(columns="chem_key").to_csv(OUT / "candidates_isoreticular.csv", index=False)
C_all = C                                                    # every kind, for the isoreticular tables below
C = C[~NODE].reset_index(drop=True)                          # candidates.csv and the tables below: the linker route, as before
C.drop(columns="chem_key").to_csv(OUT / "candidates.csv", index=False)
NN = None
if not a.no_near:
    # the k nearest ARC-MOF structures of every anchor (block space), whatever their chemistry, with the facts the
    # use-case figure needs: is it one of the anchor's linker variants (C2 chemistry), experimental, uptake, pores
    NN = pd.DataFrame(nearest)
    var_keys = set(zip(C.refcode, C.entry))
    NN["linker_variant"] = [(rc, e) in var_keys for rc, e in zip(NN.refcode, NN.neighbour)]
    # same chemistry as the anchor (another record or version of the framework itself): same nodes + linkers by MOFid,
    # or the same DB1 framework and linker tokens
    anc_by_ref = {x["refcode"]: x for x in anchors}
    def same_chem(rc, e):
        x = anc_by_ref.get(rc); c_ = chem.get(("ARC_MOF 2025", e)); p_ = db1_parse(e)
        if x is None:
            return False
        if x.get("chem") is not None and c_ is not None and c_[0] == x["chem"][0] and c_[1] == x["chem"][1]:
            return True
        return bool(x.get("db1") is not None and p_ is not None and p_[0] == x["db1"][0] and p_[1] == x["db1"][1])
    fam_of = {x["refcode"]: x["family"] for x in anchors}
    NN["same_chemistry"] = [same_chem(rc, e) or bool(re.match(r"^DB1[24]-" + fam_of.get(rc, "XXXXXX"), e))
                            for rc, e in zip(NN.refcode, NN.neighbour)]   # also the framework's own experimental records
    NN["experimental"] = NN.neighbour.map(arc_g["Experimental"]).astype(str).isin(["1", "True", "1.0"]) if "Experimental" in arc_g.columns \
        else NN.neighbour.str.startswith(("DB12", "DB14"))
    NN["csd_refcode"] = NN.neighbour.str.extract(r"^DB1[24]-([A-Z]{6}\d{0,2})")[0]
    NN["co2_uptake"] = NN.neighbour.map(arc_u); NN["df"] = NN.neighbour.map(arc_df); NN["pores_open"] = NN["df"] >= a.min_df
    NN["anchor_co2_uptake"] = NN.ref_record.map(arc_u); NN["ratio"] = NN.co2_uptake / NN.anchor_co2_uptake
    NN.to_csv(OUT / "nearest_k.csv", index=False)
elif (OUT / "nearest_k.csv").exists():                      # --no-near: the neighbourhood screen from the saved k nearest
    NN = pd.read_csv(OUT / "nearest_k.csv", dtype={"csd_refcode": str}, keep_default_na=False, na_values=[""])
    for col in ("linker_variant", "same_chemistry", "experimental", "pores_open"):
        NN[col] = NN[col].astype(str).str.lower().eq("true")
    log(f"neighbourhood screen from the existing nearest_k.csv ({len(NN):,} rows; --no-near)")
if NN is not None:
    anc_by_ref = {x["refcode"]: x for x in anchors}
    # ---- agnostic neighbourhood screen: the k nearest, whatever their chemistry, C3 alone, sorted by kind
    var_kind = dict(zip(zip(C_all.refcode, C_all.entry), C_all.c2_kind))          # the C2 kinds found (linker; node and both with --isoreticular)
    def kind_of(rc, e, same, variant):
        x = anc_by_ref.get(rc); c_ = chem.get(("ARC_MOF 2025", e)); n_ = net.get(("ARC_MOF 2025", e), "")
        if same:
            return "same chemistry"
        if (rc, e) in var_kind:
            return var_kind[(rc, e)]
        if variant:
            return "linker replaced"
        if x is None or x.get("chem") is None or c_ is None:
            return "no MOFid" if c_ is None else "other chemistry"
        nd_, lk_ = x["chem"]
        if not a.isoreticular and n_ and n_ == x["net"] and c_[0] != nd_:    # without --isoreticular these kinds are not in C
            return "node replaced" if c_[1] == lk_ else ("both replaced" if linker_change(lk_, c_[1]) else "other chemistry")
        if n_ and x["net"] and n_ != x["net"] and (c_[0] == nd_ or c_[1] == lk_):
            return "other net"                               # same nodes or same linkers, built on another net
        return "other chemistry"
    NN["kind"] = [kind_of(rc, e, sm, lv) for rc, e, sm, lv in zip(NN.refcode, NN.neighbour, NN.same_chemistry, NN.linker_variant)]
    NN["C3"] = (NN.ratio >= a.ratio) & (NN.co2_uptake - NN.anchor_co2_uptake >= a.gain) & NN.pores_open.fillna(False)
    NN["made"] = NN.experimental.to_numpy(bool) | np.array([(("ARC_MOF 2025", e) in matched_exp) for e in NN.neighbour], bool)
    def nn_chem(e):
        c_ = chem.get(("ARC_MOF 2025", e))
        return (metals_of(" ".join(c_[0])), "; ".join(sorted(c_[1]))) if c_ else ("", "")
    NN["metals"], NN["csd_linker"] = zip(*[nn_chem(e) for e in NN.neighbour])
    # C4 for the shortlist: open check (MOFid chemistry among the experimental records), then the CSD counts where searched
    NN["C4_open"] = [((c_ := chem.get(("ARC_MOF 2025", e))) is None) or ((c_[0], c_[1], net.get(("ARC_MOF 2025", e), "")) not in exp_full)
                     for e in NN.neighbour]
    if cc.exists():
        NN["csd_hits"] = [K.get((m, l), np.nan) if m and l else np.nan for m, l in zip(NN.metals, NN.csd_linker)]
        NN["C4"] = np.where(NN.csd_hits.notna(), NN.csd_hits == 0, None)
    else:
        NN["csd_hits"] = np.nan; NN["C4"] = np.where(NN.made, False, NN.C4_open)
    NN.loc[NN.made, "C4"] = False
    NN["by_smarts"] = [by_smarts(l) if l else "" for l in NN.csd_linker]
    NN.to_csv(OUT / "neighbourhood.csv", index=False)
    SL = NN[NN.C3 & ~NN.made & (NN.kind != "same chemistry")]
    SL.to_csv(OUT / "neighbourhood_shortlist.csv", index=False)        # for csd_not_made.py --set neighbourhood
    KINDS = ["same chemistry", "linker replaced", "node replaced", "both replaced", "other net", "other chemistry", "no MOFid"]
    M = ["# Neighbourhood screen against the four criteria", "",
         f"Each anchor's {a.k} nearest ARC-MOF structures in the block-weighted descriptor space (nearest_k.csv), whatever their "
         f"chemistry. C3 alone: at least {a.ratio}x the uptake of the anchor's main record and +{a.gain} mmol/g, pores open to CO2 "
         f"(largest free sphere >= {a.min_df} A). 'Made' = an experimental record or a structure match to one. C4 = "
         + ("CSD search where run (csd_not_made.py --set neighbourhood), else blank" if cc.exists() else "open check only (MOFid chemistry among the experimental records)") + ".",
         "", "## The neighbourhood by kind", "",
         "| anchor | C1 | " + " | ".join(KINDS) + " | made | pass C3 | pass C3, not made | of these: " + " / ".join(k for k in KINDS if k != "same chemistry") + " | not in the CSD (searched) |",
         "|---|---|" + "---:|" * (len(KINDS) + 3) + "---|---|"]
    c1_of = dict(zip(E.refcode, E.C1))
    for rc, g in NN.groupby("refcode"):
        sl = g[g.C3 & ~g.made & (g.kind != "same chemistry")]
        kinds = " / ".join(str(int((sl.kind == k).sum())) for k in KINDS if k != "same chemistry")
        c4 = f"{int((sl.C4 == True).sum())} ({int(sl.C4.notna().sum())})"
        M.append(f"| {rc} | {'yes' if c1_of.get(rc) else 'no'} | " + " | ".join(str(int((g.kind == k).sum())) for k in KINDS)
                 + f" | {int(g.made.sum())} | {int(g.C3.sum())} | {len(sl)} | {kinds} | {c4} |")
    # the four checks: 1 pure neighbourhood (any chemistry), 2 linker-only (same net, same node),
    # 3 isostructural (node-only), 4 isoreticular (same net; node, linker or both may change) = 2 + 3 + both changed
    M += ["", "## The four checks side by side", "",
          "Candidates per anchor that pass the distance test (C2 near for checks 2 to 4; the k nearest for check 1) and C3; in brackets "
          "'not in the CSD / searched so far' (C4; 0/0 = no CSD search run yet for these). Check 4 = check 2 + check 3 + the candidates where "
          "node and linker both changed (last column). "
          "Checks 3 and 4 need --isoreticular" + ("" if a.isoreticular else " (not set in this run)") + ".", "",
          "| anchor | 1 pure neighbourhood | 2 linker-only (same net, same node) | 3 isostructural (node-only) | 4 isoreticular (same net, node and/or linker) | of 4: both changed |",
          "|---|---:|---:|---:|---:|---:|"]
    def cnt(g, near=True):                                  # "passing (not in the CSD / searched)"
        ok = (g.C3 == True) & ((g.C2_near == True) if near else True)
        return f"{int(ok.sum())} ({int((ok & (g.C4 == True)).sum())}/{int((ok & g.C4.notna()).sum())})"
    tot = {k: [0, 0, 0] for k in range(5)}
    for x in anchors:
        rc = x["refcode"]; ga = C_all[C_all.refcode == rc]; nn = NN[NN.refcode == rc]
        sl = nn[nn.C3 & ~nn.made & (nn.kind != "same chemistry")]
        if not len(ga) and not len(nn):
            continue
        g2, g3, g4, gb = ga[ga.c2_kind == "linker replaced"], ga[ga.c2_kind == "node replaced"], ga, ga[ga.c2_kind == "both replaced"]
        M.append(f"| {rc} | {len(sl)} ({int((sl.C4 == True).sum())}/{int(sl.C4.notna().sum())}) | {cnt(g2)} | {cnt(g3) if a.isoreticular else '-'} | "
                 f"{cnt(g4) if a.isoreticular else '-'} | {cnt(gb) if a.isoreticular else '-'} |")
        for i, g in ((2, g2), (3, g3), (4, g4), (0, gb)):
            ok = (g.C3 == True) & (g.C2_near == True)
            tot[i][0] += int(ok.sum()); tot[i][1] += int((ok & (g.C4 == True)).sum()); tot[i][2] += int((ok & g.C4.notna()).sum())
        tot[1][0] += len(sl); tot[1][1] += int((sl.C4 == True).sum()); tot[1][2] += int(sl.C4.notna().sum())
    f_ = lambda i: f"{tot[i][0]} ({tot[i][1]}/{tot[i][2]})" if (a.isoreticular or i in (1, 2)) else "-"
    M.append(f"| **all anchors** | {f_(1)} | {f_(2)} | {f_(3)} | {f_(4)} | {f_(0)} |")
    M += ["", "Check 1 counts structures among the k nearest of the anchor's main record that pass C3 and are not made (any chemistry, any net); "
          "its C4 is the CSD search of the structure's metals with every one of its linkers. Checks 2 to 4 count C2 candidates (same net) that are "
          "among the k nearest under all three weightings and pass C3; their C4 is the CSD search of the new metal and/or new linker. "
          "Column c2_kind in the candidate files: 'linker replaced' = check 2, 'node replaced' = check 3, 'both replaced' = the rest of check 4."]
    M += ["", "## Shortlist: pass C3 among the k nearest, not made (by kind, highest uptake first)", "",
          "| anchor | structure | kind | metals | linkers | CO2 candidate / anchor (mmol/g) | rank | C4 |", "|---|---|---|---|---|---|---:|---|"]
    for r in SL.sort_values("co2_uptake", ascending=False).head(60).itertuples():
        c4 = "-" if r.C4 is None or (isinstance(r.C4, float) and np.isnan(r.C4)) else ("not found" if r.C4 else "found")
        M.append(f"| {r.refcode} | {r.neighbour} | {r.kind} | {r.metals or '-'} | {(r.csd_linker or '-')[:60]} | {r.co2_uptake:.2f} / {r.anchor_co2_uptake:.2f} | {r.rank} | {c4} |")
    M += ["", "## Reading the comparison", "",
          "- The four criteria ask for a variant of the made framework (same net; linker replaced, or with --isoreticular the node or both). "
          "The neighbourhood screen asks only for closeness in the descriptor space; its 'other net' and 'other chemistry' rows are "
          "what the net and chemistry conditions of C2 remove.",
          "- The descriptor space (RACs and pore geometry) does not encode the net, so the k nearest include structures on other nets; "
          "the 'other net' column says how many.",
          "- Uptakes in this screen are compared with the anchor's main record, not with the generator-matched reference record used in "
          "candidates.csv, so a value can differ slightly between the two routes.",
          "- C4 here is per structure chemistry (metals + every linker); it is final only after csd_not_made.py --set neighbourhood has run.",
          "- MOFid puts every fragment with a metal atom on the node side, so a linker carrying a metal group (the lithium alkoxide "
          "substituents of some DB1 mixed-linker names, '[Li]O...') reads as a node change: such rows land in 'node replaced' or "
          "'both replaced' although the inorganic node is the same. Check the metals column before counting them as a metal swap."]
    (OUT / "neighbourhood.md").write_text("\n".join(M) + "\n", encoding="utf-8")
    log(f"neighbourhood screen: {len(NN):,} neighbours, {int(NN.C3.sum())} pass C3, shortlist (not made) {len(SL)}; wrote neighbourhood.md")

# ------------------------------------------------------------ summary
L = ["# Four criteria for a hypothetical worth making", "",
     f"Frozen tables `{B}`; anchors = {len(anchors)} refcodes that a hypothetical matches as a structure (realised_hyp.py). "
     f"Chemistry: {CANON}. C2 near = among the anchor's {a.k} nearest in all three weightings (ARC-MOF database rows only). "
     f"C3 clearly higher = at least {a.ratio}x and +{a.gain} mmol/g, same source and method, with pores open to CO2 (largest free sphere >= {a.min_df} A). C4 = {C4_ROUTE}.", "",
     "## C1, measured evidence per anchor", "",
     "| refcode | realised as | water label (WS24) | measured Td, C (MOFSimplify) | NIST CO2 isotherms (papers; link status) | NIST q at 0.15 bar, median | stability | CO2 | C1 |",
     "|---|---|---|---|---|---:|---|---|---|"]
an = {x["refcode"]: x for x in anchors}
for r in E.sort_values(["C1", "nist_isotherms"], ascending=False).itertuples():
    L.append(f"| {r.refcode} | {an[r.refcode]['hyps'][:60]} | {r.water_label or '-'} | {r.measured_Td_C or '-'} | "
             f"{r.nist_isotherms} ({r.nist_papers}; {r.nist_link_status or '-'}) | {r.nist_q015_median if pd.notna(r.nist_q015_median) else '-'} | "
             f"{'yes' if r.C1_stability else 'no'} | {'yes' if r.C1_co2 else 'no'} | {'yes' if r.C1 else 'no'} |")
C1_RULE = {"either": "measured stability OR measured CO2 (relaxed)", "both": "measured stability AND measured CO2",
           "co2": "measured CO2", "stability": "measured stability"}[a.c1]
L += ["", f"C1 = {C1_RULE}: holds for {int(E.C1.sum())} of {len(E)} anchors (stability {int(E.C1_stability.sum())}, CO2 {int(E.C1_co2.sum())}, "
      f"both {int(E.C1_strict.sum())}). NIST isotherms are linked by DOI (csd_doi_hits.csv; "
      "'several' = the paper reports more than one structure, a weaker link) or by name (the family's CoRE MOF 2025 or WS24 "
      "name equal to co2_check.py's framework label, ignoring case and punctuation). Both routes are on the NIST must-fix list.", "",
      "## Candidates, criterion by criterion", "",
      "| anchor | C2 chemistry | placed in ARC-MOF space | C2 near | with comparable simulated CO2 | C3 | C4 (not found as made) | flagged: same chemistry on another net | all four |",
      "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
for ref, g in C.groupby("refcode"):
    L.append(f"| {ref} | {len(g)} | {int(g.C2_near.notna().sum())} | {int((g.C2_near == True).sum())} | "
             f"{int(g.C3.notna().sum())} | {int((g.C3 == True).sum())} | {int((g.C4 == True).sum())} of {int(g.C4.notna().sum())} | {int((g.C4_flag != '').sum())} | {int(g.all_four.sum())} |")
L.append(f"| **all** | {len(C)} | {int(C.C2_near.notna().sum())} | {int((C.C2_near == True).sum())} | {int(C.C3.notna().sum())} | "
         f"{int((C.C3 == True).sum())} | {int((C.C4 == True).sum())} of {int(C.C4.notna().sum())} | {int((C.C4_flag != '').sum())} | {int(C.all_four.sum())} |")
noc = [x["refcode"] for x in anchors if x["refcode"] not in set(C.refcode)]
L += ["", f"Anchors with no C2 candidate: {len(noc)} ({', '.join(noc)}). Reasons: no MOFid chemistry or net for the anchor, "
      "or no hypothetical with the same nodes and net and the linker replaced (by one or more linkers, fully or in part).", ""]
best = C[(C.C2_near == True) & (C.C3 == True)].sort_values("co2_candidate", ascending=False)
L += ["## Candidates passing C2 near and C3 (C1 and C4 shown)", "",
      "| anchor | candidate | replaced -> by | CO2 candidate / anchor (mmol/g) | C1 anchor | C4 | flag |", "|---|---|---|---|---|---|---|"]
for r in best.head(40).itertuples():
    L.append(f"| {r.refcode} | {r.source}: {r.entry} | {r.replaced[:40]} -> {r.by[:40]} | {r.co2_candidate:.2f} / {r.co2_anchor:.2f} | "
             f"{'yes' if r.C1 else 'no'} | {'-' if r.C4 is None or (isinstance(r.C4, float) and np.isnan(r.C4)) else ('yes' if r.C4 else 'no')} | {r.C4_flag} |")
if best.empty:
    L.append("| none | | | | | | |")
if a.isoreticular:
    N_ = C_all[C_all.c2_kind != "linker replaced"]
    L += ["", "## Version B (--isoreticular): same net, node swapped or node and linker both replaced", "",
          f"{len(N_)} candidates around {N_.refcode.nunique()} anchors (candidates_isoreticular.csv; MOFid route only, the DB1 names carry the metal "
          "in the framework token). Counted apart from the linker route above. For a node swap C4 searches the CSD for the new metal with "
          "the anchor's linker(s); for 'both' for the new metal with the new linker(s). 'replaced -> by' lists the linker change, then '|' the node change.", "",
          "| anchor | kind | candidates | C2 near | C3 | C4 (not found as made) | all four |", "|---|---|---:|---:|---:|---:|---:|"]
    for (ref, kd), g in N_.groupby(["refcode", "c2_kind"]):
        L.append(f"| {ref} | {kd} | {len(g)} | {int((g.C2_near == True).sum())} | {int((g.C3 == True).sum())} | {int((g.C4 == True).sum())} of {int(g.C4.notna().sum())} | {int(g.all_four.sum())} |")
    L += ["", "| anchor | candidate | kind | replaced -> by | CO2 candidate / anchor (mmol/g) | C2 near | C4 |", "|---|---|---|---|---|---|---|"]
    for r in N_[N_.C3 == True].sort_values("co2_candidate", ascending=False).head(40).itertuples():
        L.append(f"| {r.refcode} | {r.source}: {r.entry} | {r.c2_kind} | {r.replaced[:50]} -> {r.by[:50]} | {r.co2_candidate:.2f} / {r.co2_anchor:.2f} | "
                 f"{'yes' if r.C2_near == True else 'no'} | {'-' if r.C4 is None or (isinstance(r.C4, float) and np.isnan(r.C4)) else ('yes' if r.C4 else 'no')} |")
L += ["", "## Limits", "",
      "- C2 near and C3 exist only where candidate and anchor share a source with descriptors or simulated CO2 (ARC-MOF; "
      "Boyd-Woo for C3). Our own RACs for every source would remove this.",
      "- C4 checks the experimental structures we hold with a MOFid (CoRE MOF 2019, CoRE MOF 2025, QMOF), not the whole CSD; "
      "a DB1 candidate (name route) gets only the structure check.",
      "- Simulated uptake is a mixture value at 298 K; the anchor's NIST median is pure CO2 at 0.15 bar read off isotherms. "
      "They are different experiments; C1 asks only that a measurement exists.",
      "- Predicted stability (CoRE MOF 2025) is not used in any criterion."]
(OUT / "criteria.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("\n".join(L)); log(f"wrote {OUT}/criteria.md, candidates.csv, anchors_evidence.csv")
