"""NIST adsorption source (NIST/ARPA-E Database of Novel and Emerging Adsorbent Materials, "ISODB";
"expadsorp" in OntoMOFs_vkg) as one entry per isotherm, with its materials linked to the other sources.

Run from the top folder:
    CSV_DIR=results/inputs_release_20261118_by_framework
    ~/.venvs/mof/bin/python nist/nist_isotherms.py --csv-dir "$CSV_DIR"

Today nist_exp.csv has one row per isotherm POINT, and the graph turns every row into its own "MOF".
The `doi` column is really NIST's isotherm file name (paper DOI without the slash + ".isothermN"),
so it is already a unique isotherm key: 2,768 isotherms, the same count Fig. 1(a) gets by grouping on
doi + material + gas + temperature.

Writes results/nist/:
  nist_isotherms.csv        one row per isotherm (conditions, units, point count, points as JSON)
  nist_isotherm_points.csv  one row per point, keyed by isotherm_id (old db_id kept for tracing)
  nist_material_links.csv   NIST material -> other source record, with method, relation and confidence
  nist_materials.csv        one row per NIST material, best link
  nist_summary.md           counts
CSD licence: link rows whose evidence comes from the CSD (synonyms, publication DOI) are flagged
uses_csd=True and must stay on this machine; only the counts in nist_summary.md may be shared.

How links are made (each link row says which):
  name      the NIST material name equals a name another source gives a structure (CSD synonym,
            CoRE MOF 2025 `name`, WS24 name in manuscript / common name), after normalising case and
            spaces; or equals it after the small alias list below (CuBTC = HKUST-1, IRMOF-1 = MOF-5...).
  doi       the isotherm's paper is the paper of a structure in a source with DOIs (CSD publication
            DOI, CoRE 2019/2025, QMOF, MOFSimplify thermal, WS24) or of a Park synthesis record.
Relation:  same_framework  the whole NIST name is a known name
           modified_from   the NIST material is a known framework with something added after synthesis
                           (doped, amine-grafted, guest-loaded)
           contains        the NIST material is a composite (MOF plus graphene oxide, polymer, silica ...)
                           and the known name is the MOF inside it; a composite is its own kind of entry
           derived_from    a known name sits inside the NIST name (composite, loaded, cycled,
                           ion-exchanged, washed ... sample): "UiO-66/GO-5" -> UiO-66
           same_paper      only the DOI is shared and the names do not confirm which structure
  full CSD  nist/csd_doi_lookup.py searched the whole CSD for each NIST paper (results/nist/csd_doi_hits.csv)
  curated   nist/known_frameworks.csv: well-known frameworks with the paper that first reported them and
            the refcode family from that paper (proposed by nist/known_frameworks.py, checked by hand).
Confidence: high    name and DOI agree (same paper and same name), or a curated row marked checked
            medium  name only (same_framework), or DOI only when the paper has one NIST material and
                    one structure family
            low     derived_from, or same_paper with several candidates
            (curated rows not yet checked count as medium)
"""
import argparse, json, re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
STACK = HERE.parent
REFCODE = re.compile(r"^[A-Z]{6}([0-9]{2})?$")
RANK = {"high": 3, "medium": 2, "low": 1}

# Name-to-name aliases (edit freely). Left side: name as NIST writes it; right side: name other sources use.
ALIASES = {
    "cubtc": "hkust-1", "cu-btc": "hkust-1", "cu3(btc)2": "hkust-1", "basolitec300": "hkust-1",
    "irmof-1": "mof-5", "uio-66(zr)": "uio-66", "uio-67(zr)": "uio-67",
    "mil-47(v)": "mil-47", "mil-101(cr)": "mil-101", "cr-mil-101": "mil-101", "cr-mil(101)": "mil-101",
    "zif-8(zn)": "zif-8", "amino-mil-53(al)": "nh2-mil-53(al)",
}
for m in ["Mg", "Co", "Ni", "Zn", "Mn", "Cu", "Fe"]:   # MOF-74 family = CPO-27-M = M2(dobdc)
    for k in [f"{m}-mof-74", f"mof-74-{m}", f"mof-74({m})", f"{m}2(dobdc)", f"{m}-dobdc", f"{m}mof-74"]:
        ALIASES[k.lower()] = f"cpo-27-{m.lower()}"


def norm_name(s):
    s = str(s).strip().lower().replace("–", "-").replace("—", "-").replace("‐", "-")
    return re.sub(r"\s+", "", s)


# Paper-local or generic labels that name different frameworks in different papers: never matched on.
GENERIC = re.compile(r"^([a-z]{1,2}-?)?(mof|mofs|cp|zmof|bio-mof)$|^mof-?[0-9][a-z]?$|^(compound|complex)")


def usable(n):
    """Names worth matching on: not '2', '1a', 'Cu-MOF', 'MOF-1' or catena-... chemical names."""
    return (len(n) >= 4 and re.search(r"[a-z]", n) and not n.startswith("catena") and len(n) <= 40
            and not GENERIC.match(n)) or n == "mof-5"


def variants(nm):
    """The same name written other ways: alias, and MIL-53(Cr) = Cr-MIL-53 = MIL-53-Cr."""
    out = [ALIASES.get(nm, nm)]
    m = re.match(r"^(.+?)\(([a-z]{1,2})\)$", nm) or re.match(r"^([a-z]{1,2})-(.+)$", nm)
    if m:
        a, b = m.groups()
        base, metal = (a, b) if nm.endswith(")") else (b, a)
        out += [f"{base}({metal})", f"{metal}-{base}", f"{base}-{metal}"]
    return [ALIASES.get(v, v) for v in out]


def norm_doi(s):
    s = s.astype(str).str.strip().str.lower()
    s = s.str.replace(r"^https?://(dx\.)?doi\.org/", "", regex=True).str.replace(r"^doi:", "", regex=True)
    s = s.str.rstrip(".,; ")
    return s.where(s.str.match(r"^10\.\d{4,9}/"))


def family(s):
    s = s.astype(str).str.strip().str.upper().str.extract(r"^([A-Z]{6}(?:[0-9]{2})?)")[0]
    return s.str[:6]


def read(csv_dir, f, cols=None):
    return pd.read_csv(csv_dir / f, usecols=cols, low_memory=False)


# ---------------------------------------------------------------- isotherms
def isotherms(nist):
    n = nist.copy()
    n["isotherm_id"] = n["doi"].astype(str)
    paper = n.isotherm_id.str.replace(r"\.isotherm[\w\-]*$", "", regex=True, flags=re.I)
    n["paper_doi"] = paper.str.replace(r"^(10\.\d{4,5})/?", r"\1/", regex=True).str.lower()
    n["point_index"] = n.groupby("isotherm_id").cumcount()
    g = n.groupby("isotherm_id", sort=False)
    iso = g.agg(paper_doi=("paper_doi", "first"), material=("material", "first"), gas=("gas", "first"),
                adsorbate_inchikey=("InChIKey", "first"), temperature_K=("temperature_K", "first"),
                pressure_units=("pressure_units", "first"), adsorption_units=("adsorption_units", "first"),
                n_points=("pressure", "size"), pressure_min=("pressure", "min"), pressure_max=("pressure", "max"),
                adsorption_max=("adsorption", "max"), min_composition=("composition", "min"),
                n_materials=("material", "nunique"), n_temperatures=("temperature_K", "nunique")).reset_index()
    assert (iso.n_materials == 1).all() and (iso.n_temperatures == 1).all(), "isotherm id not unique to one material/T"
    iso["mixture"] = iso.min_composition < 1
    iso["points_json"] = g[["pressure", "adsorption"]].apply(lambda d: json.dumps(d.round(6).values.tolist())).values
    iso = iso.drop(columns=["n_materials", "n_temperatures", "min_composition"])
    iso = add_isodb(iso)
    pts = n[["isotherm_id", "point_index", "pressure", "adsorption", "total_adsorption", "composition", "db_id"]]
    return iso, pts


def add_isodb(iso):
    """If nist/fetch_nist_isodb.py has saved NIST's isotherm list, take the real DOI (the file name drops
    hyphens, so 24 papers' DOIs cannot be rebuilt from it) and NIST's category: exp(eriment), sim(ulation),
    mod(el), or blank (not stated)."""
    f = STACK / "results" / "nist" / "isodb" / "isotherms.json"
    if not f.exists():
        iso["nist_category"] = None
        return iso
    rec = {str(r.get("filename", "")).lower(): r for r in json.loads(f.read_text(encoding="utf-8"))}
    hit = iso.isotherm_id.str.lower().map(rec)
    doi = hit.map(lambda r: str(r.get("DOI") or "").strip().lower() if isinstance(r, dict) else "")
    iso["paper_doi"] = doi.where(doi.str.startswith("10."), iso.paper_doi)
    iso["nist_category"] = hit.map(lambda r: (r.get("category") or "not stated") if isinstance(r, dict) else None)
    return iso


# ---------------------------------------------------------------- name and DOI indexes
def indexes(csv_dir):
    """name -> {(family, evidence, uses_csd)}, doi -> {(family, evidence, uses_csd)}, park doi -> names."""
    names, dois = {}, {}
    def add(idx, key, fam, ev, csd):
        if isinstance(key, str) and isinstance(fam, str):
            idx.setdefault(key, set()).add((fam, ev, csd))

    c = read(csv_dir, "csd_final2.csv", ["CSD refcode", "synonyms", "pub_doi"])
    c["fam"] = family(c["CSD refcode"])
    for fam, syn in zip(c.fam, c.synonyms):
        if isinstance(syn, str):
            for s in syn.split(";"):
                if usable(norm_name(s)):
                    add(names, norm_name(s), fam, "CSD synonym", True)
    for fam, d in zip(c.fam, norm_doi(c.pub_doi)):
        add(dois, d, fam, "CSD publication DOI", True)

    c25 = read(csv_dir, "CR_CoRE_MOF_2025_merged_output2.csv", ["name", "DOI", "csd_refcode"])
    c25["fam"] = family(c25.csd_refcode)
    for fam, nm, d in zip(c25.fam, c25["name"], norm_doi(c25.DOI)):
        if usable(norm_name(nm)):
            add(names, norm_name(nm), fam, "CoRE MOF 2025 name", False)
        add(dois, d, fam, "CoRE MOF 2025 DOI", False)

    c19 = read(csv_dir, "core2019final2.csv", ["DOI_public", "csd_refcode"])
    for fam, d in zip(family(c19.csd_refcode), norm_doi(c19.DOI_public)):
        add(dois, d, fam, "CoRE MOF 2019 DOI", False)

    q = read(csv_dir, "qmoffinal.csv", ["name", "csdrefcode", "info.doi"])
    qfam = q["name"].astype(str).str.extract(r"^([A-Za-z]{6})[0-9]{0,2}(?:_|$)")[0].str.upper().fillna(family(q.csdrefcode))
    for fam, d in zip(qfam, norm_doi(q["info.doi"])):
        add(dois, d, fam, "QMOF DOI", False)

    t = read(csv_dir, "full_TSD_data_edited.csv", ["refcode", "doi"])
    for fam, d in zip(family(t.refcode), norm_doi(t.doi)):
        add(dois, d, fam, "MOFSimplify thermal DOI", False)

    w = read(csv_dir, "labels_WS24s_edited.csv")
    w["fam"] = family(w.refcode)
    for fam, a, b, d in zip(w.fam, w["name in manuscript"], w["common name"], norm_doi(w.DOI)):
        for nm in (a, b):
            if isinstance(nm, str) and usable(norm_name(nm)):
                add(names, norm_name(nm), fam, "WS24 name", False)
        add(dois, d, fam, "WS24 DOI", False)

    p = read(csv_dir, "park_mof_final3.csv", ["name", "doi"]).drop_duplicates()
    p["d"] = norm_doi(p.doi)
    park = p.dropna(subset=["d"]).groupby("d")["name"].apply(lambda s: sorted(set(s.astype(str)))).to_dict()
    return names, dois, park


# ---------------------------------------------------------------- linking
def known_names_in(material, names):
    """Known names found in a NIST material name: (exact match or None, longest contained name or None)."""
    nm = norm_name(material)
    if not usable(nm):
        return None, None
    exact = next((v for v in variants(nm) if v in names), None)
    if exact:
        return exact, None
    # a known name inside the NIST name, bounded by non-name characters (not '-': NH2-MIL-53 is not MIL-53)
    raw = str(material).strip().lower()
    best = None
    for k in list(ALIASES) + list(names):
        tgt = ALIASES.get(k, k)
        if tgt not in names or len(k) < 4 or k not in nm:
            continue
        pat = r"(?:^|[^a-z0-9\-])" + r"\s*".join(map(re.escape, k)) + r"(?:[^a-z0-9\-]|$)"
        if re.search(pat, raw) and (best is None or len(k) > len(best[0])):
            best = (k, tgt)
    return None, (best[1] if best else None)


# NIST material types. A composite is the MOF plus another material (graphene oxide, polymer, silica, amine
# polymer, nanotubes, ionic liquid ...): its own kind of entry that CONTAINS a framework. A modified framework
# is the MOF with something added after synthesis (guest loading, doping, grafted amines).
COMPOSITE = re.compile(r"/|@|matrimid|\bin pvp\b|graphite oxide|\bgo\b|\bgo-|\bgnp\b|cnt|cnf|\bpei\b|pei-|\d+pei"
                       r"|tepa|mcm-41|sba-15|tio2|\[bmim\]|hybrid|membrane|composite|mixed.matrix|wt%|\bmr\b", re.I)
MODIFIED = re.compile(r"loaded|doped|grafted|picolylamine|\(en\)|exchanged|impregnated|appended", re.I)


def material_type(name):
    n = re.sub(r"(mmol|mg|cm3|ml)\s*/\s*g", "", str(name), flags=re.I)   # units, not composites
    if COMPOSITE.search(n):
        return "composite"
    if MODIFIED.search(n):
        return "modified framework"
    return "framework"


def link(iso, names, dois, park):
    rows = []
    per_mat = iso.groupby("material")
    papers_mats = iso.groupby("paper_doi").material.nunique()
    for mat, d in per_mat:
        exact, inside = known_names_in(mat, names)
        nm_key = exact or inside
        name_fams = {}
        for fam, ev, csd in names.get(nm_key, set()):
            name_fams.setdefault(fam, (set(), False))
            name_fams[fam] = (name_fams[fam][0] | {ev}, name_fams[fam][1] or csd)
        rel_name = "same_framework" if exact else "derived_from"
        if material_type(mat) == "composite":
            rel_name = "contains"           # a composite contains the framework; never the same entry
        for paper, dp in d.groupby("paper_doi"):
            n_iso = len(dp)
            doi_fams = {}
            for fam, ev, csd in dois.get(paper, set()):
                doi_fams.setdefault(fam, (set(), False))
                doi_fams[fam] = (doi_fams[fam][0] | {ev}, doi_fams[fam][1] or csd)
            both = set(name_fams) & set(doi_fams)
            if both:
                for fam in both:
                    rows.append(dict(material=mat, paper_doi=paper, target_source="refcode family", target_id=fam,
                                     relation=rel_name, method="name+doi", matched_name=nm_key,
                                     evidence="; ".join(sorted(name_fams[fam][0] | doi_fams[fam][0])),
                                     uses_csd=name_fams[fam][1] or doi_fams[fam][1],
                                     confidence="high" if exact else "medium", n_isotherms=n_iso))
            elif doi_fams:
                # one material in the paper and one structure family; not when the name already points elsewhere
                single = papers_mats.get(paper, 0) == 1 and len(doi_fams) == 1 and not exact
                for fam, (ev, csd) in doi_fams.items():
                    rows.append(dict(material=mat, paper_doi=paper, target_source="refcode family", target_id=fam,
                                     relation="same_framework" if single else "same_paper", method="doi",
                                     matched_name=None, evidence="; ".join(sorted(ev)), uses_csd=csd,
                                     confidence="medium" if single else "low", n_isotherms=n_iso))
            for pname in park.get(paper, []):
                same = norm_name(pname) in (norm_name(mat), nm_key)
                rows.append(dict(material=mat, paper_doi=paper, target_source="Park synthesis", target_id=pname,
                                 relation="same_framework" if same else "same_paper",
                                 method="name+doi" if same else "doi", matched_name=pname if same else None,
                                 evidence="Park DOI", uses_csd=False, confidence="high" if same else "low",
                                 n_isotherms=n_iso))
        # name-only links for families not already confirmed by a DOI for this material
        done = {r["target_id"] for r in rows if r["material"] == mat and r["method"] == "name+doi"}
        for fam, (ev, csd) in name_fams.items():
            if fam in done:
                continue
            rows.append(dict(material=mat, paper_doi=None, target_source="refcode family", target_id=fam,
                             relation=rel_name, method="name", matched_name=nm_key, evidence="; ".join(sorted(ev)),
                             uses_csd=csd, confidence="medium" if exact else "low", n_isotherms=len(d)))
    return pd.DataFrame(rows)


def curated(iso, dois, names=None, path=HERE / "known_frameworks.csv"):
    """Links from the hand-made dictionary of well-known frameworks (rows with a refcode filled in)."""
    if not path.exists():
        return pd.DataFrame()
    ours = {f for idx in (dois, names or {}) for v in idx.values() for f, _, _ in v}
    kf = pd.read_csv(path, dtype=str).fillna("")
    n_iso = iso.groupby("material").size()
    rows = []
    for _, r in kf[kf.refcode != ""].iterrows():
        if r.nist_name not in n_iso.index:
            continue
        d = norm_doi(pd.Series([r.paper_doi])).iloc[0]
        for fam in [f.strip().upper()[:6] for f in r.refcode.split(";") if f.strip()]:
            ev = {e for f2, e, _ in dois.get(d, set()) if f2 == fam} if isinstance(d, str) else set()
            chk = r.checked.strip().lower()
            checked = chk in ("yes", "chem")      # yes = read by hand; chem = metal, linker, crystal system matched
            conf = "low" if r.relation == "derived_from" else ("high" if checked else "medium")
            rows.append(dict(material=r.nist_name, paper_doi=r.paper_doi or None, target_source="refcode family",
                             target_id=fam, relation=r.relation, method="curated", matched_name=r.framework,
                             evidence=f"original paper ({r.paper})"
                                      + {"yes": ", checked by hand", "chem": ", chemistry matched by script"}.get(chk, "")
                                      + (f"; {'; '.join(sorted(ev))}" if ev else "")
                                      + ("" if fam in ours else "; structure in the CSD only"),
                             uses_csd=not any("CSD" not in e for e in ev), confidence=conf,
                             n_isotherms=int(n_iso[r.nist_name])))
    return pd.DataFrame(rows)


def full_csd(iso, path):
    """Links from nist/csd_doi_lookup.py (whole CSD searched for each NIST paper): an entry named like the
    material -> high; the paper's only structure -> medium. Several unnamed structures are not linked."""
    if not path.exists():
        return pd.DataFrame()
    h = pd.read_csv(path)
    h = h[h.proposed.astype(str).str.lower() == "true"].drop_duplicates(["material", "family"])
    n_iso = iso.groupby("material").size()
    rows = []
    for _, r in h.iterrows():
        named = str(r.name_match).lower() == "true"
        rows.append(dict(material=r.material, paper_doi=r.paper_doi, target_source="refcode family",
                         target_id=r.family, relation="same_framework",
                         method="name+doi (full CSD)" if named else "doi (full CSD)", matched_name=None,
                         evidence="CSD entry from the same paper" + (" with the same name" if named else ", only one")
                                  + ("" if str(r.in_our_sources).lower() == "true" else "; structure in the CSD only"),
                         uses_csd=True, confidence="high" if named else "medium",
                         n_isotherms=int(n_iso.get(r.material, 0))))
    return pd.DataFrame(rows)


def materials_table(iso, links):
    m = iso.groupby("material").agg(n_isotherms=("isotherm_id", "size"), n_papers=("paper_doi", "nunique"),
                                    n_points=("n_points", "sum")).reset_index()
    if len(links):
        links = links.assign(r=links.confidence.map(RANK))
        best = links.sort_values("r", ascending=False).groupby("material").agg(
            best_confidence=("confidence", "first"), best_relation=("relation", "first"),
            best_method=("method", "first"), matched_name=("matched_name", "first"))
        fams = links[(links.target_source == "refcode family")].groupby("material").agg(
            n_families=("target_id", "nunique"))
        fams_hi = links[(links.target_source == "refcode family") & (links.r >= 2)].groupby("material").agg(
            n_families_medium_or_high=("target_id", "nunique"))
        public = links[~links.uses_csd].assign(r=lambda x: x.confidence.map(RANK)).groupby("material").agg(
            best_confidence_public=("r", "max"))
        m = m.merge(best, on="material", how="left").merge(fams, on="material", how="left") \
             .merge(fams_hi, on="material", how="left").merge(public, on="material", how="left")
        inv = {v: k for k, v in RANK.items()}
        m["best_confidence_public"] = m.best_confidence_public.map(inv)
    m.insert(1, "material_type", m.material.map(material_type))
    m["best_confidence"] = m.best_confidence.fillna("none")
    m["best_confidence_public"] = m.best_confidence_public.fillna("none")
    return m.sort_values("n_isotherms", ascending=False)


def summary(iso, pts, links, mats):
    L = ["# NIST adsorption: isotherms and material links", "",
         f"- Points (rows in nist_exp.csv, today each one a \"MOF\" in the graph): {len(pts):,}",
         f"- Isotherms: {len(iso):,} (from {iso.paper_doi.nunique():,} papers); materials: {iso.material.nunique():,}",
         f"- Gases: {', '.join(iso.gas.unique())}; temperatures {iso.temperature_K.min():g}-{iso.temperature_K.max():g} K;"
         f" {iso.adsorption_units.nunique()} adsorption units; {int(iso.mixture.sum())} mixture isotherms",
         f"- Points per isotherm: median {iso.n_points.median():g}, max {iso.n_points.max()}",
         f"- NIST category (from ISODB, if fetched): {iso.nist_category.value_counts(dropna=False).to_dict()}", "",
         "## Material types", "",
         "| type | materials | isotherms |", "|---|---:|---:|"]
    for t, g in mats.groupby("material_type"):
        L.append(f"| {t} | {len(g)} | {int(g.n_isotherms.sum()):,} |")
    L += ["", "Composites (MOF plus another material) are their own kind of entry: they link to the framework",
          "they contain (relation `contains`) and are left out of the link counts below.", "",
         "## Frameworks and modified frameworks linked (best link per material)", "",
         "| best link | materials | isotherms | materials, public evidence only (no CSD) |", "|---|---:|---:|---:|"]
    comp = mats[mats.material_type == "composite"]
    mats = mats[mats.material_type != "composite"]
    for c in ["high", "medium", "low", "none"]:
        sel = mats.best_confidence == c
        L.append(f"| {c} | {int(sel.sum())} | {int(mats.n_isotherms[sel].sum()):,} | "
                 f"{int((mats.best_confidence_public == c).sum())} |")
    if len(links):
        L += ["", "## Link rows by method and relation", "",
              "| method | relation | confidence | rows | materials |", "|---|---|---|---:|---:|"]
        for (a, b, c), g in links.groupby(["method", "relation", "confidence"]):
            L.append(f"| {a} | {b} | {c} | {len(g)} | {g.material.nunique()} |")
    if len(links):
        only = links[links.evidence.astype(str).str.contains("CSD only") & links.confidence.isin(["high", "medium"])]
        only_mats = set(only.material) - set(links[~links.evidence.astype(str).str.contains("CSD only")
                                                   & links.confidence.isin(["high", "medium"])].material)
        L += ["", f"Frameworks whose only medium/high link is a structure in the CSD but in none of our tables: "
              f"{len(only_mats & set(mats.material))}"]
    L += ["", f"Composites: {len(comp)} materials, {int(comp.n_isotherms.sum()):,} isotherms; "
          f"{int(comp.best_relation.eq('contains').sum())} linked to the framework they contain (by name)."]
    sel = mats.best_relation == "same_framework"
    L += ["", f"Materials whose own name (not a composite or treated sample) links at medium or high: "
          f"{int((sel & mats.best_confidence.isin(['high', 'medium'])).sum())}",
          f"Isotherms on those materials: {int(mats.n_isotherms[sel & mats.best_confidence.isin(['high', 'medium'])].sum()):,}"]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv-dir", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=STACK / "results" / "nist")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    nist = read(a.csv_dir, "nist_exp.csv")
    iso, pts = isotherms(nist)
    names, dois, park = indexes(a.csv_dir)
    links = link(iso, names, dois, park)
    links = pd.concat([links, curated(iso, dois, names), full_csd(iso, a.out / "csd_doi_hits.csv")], ignore_index=True)
    comp = links.material.map(material_type).eq("composite") & links.relation.isin(["same_framework", "derived_from"])
    links.loc[comp, "relation"] = "contains"
    mod = links.material.map(material_type).eq("modified framework") & links.relation.eq("derived_from")
    links.loc[mod, "relation"] = "modified_from"
    mats = materials_table(iso, links)
    iso.to_csv(a.out / "nist_isotherms.csv", index=False)
    pts.to_csv(a.out / "nist_isotherm_points.csv", index=False)
    links.to_csv(a.out / "nist_material_links.csv", index=False)
    mats.to_csv(a.out / "nist_materials.csv", index=False)
    s = summary(iso, pts, links, mats)
    (a.out / "nist_summary.md").write_text(s, encoding="utf-8")
    print(s)


if __name__ == "__main__":
    main()
