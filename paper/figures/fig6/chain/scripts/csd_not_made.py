"""C4 with a CSD licence: is a candidate hypothetical's chemistry already in the CSD?

Optional step for users who hold a CSD licence; without it recommend.py falls back to the open check (CoRE MOF, QMOF).
For each candidate from recommend.py (results/realised_hyp/candidates.csv), the new linker is searched as a
substructure in CSD entries that contain the candidate's node metal(s). Carboxylates are written so that the acid, the
anion and the metal-bound form all match. A hit means 'the node metal and this linker (or a further substituted
version of it) occur together in a deposited structure': the framework may exist, and the hits are checked by hand
before anything is recommended. Zero hits = not in the CSD as far as this search can tell.

Run with the CCDC python (CSD licence: the hit refcodes stay on this machine, in results/realised_hyp/csd_hits_local.csv;
csd_check.csv holds counts only and is what recommend.py reads):
  cd paper
  /mnt/d/CCDC/ccdc-software/csd-python-api/miniconda/python.exe "$(wslpath -w realised_hyp/csd_not_made.py)" --set near_c3

--set near_c3 (default): candidates passing C2 near and C3 (needs the full recommend.py run with descriptors);
--set c3: every candidate passing C3; --set all: every C2 candidate (slow: one search per linker and metal set).
--set isoreticular: version B, candidates_isoreticular.csv (node swapped: the new metal with the anchor's linker;
both replaced: the new metal with the new linker), those passing C2 near and C3.
--set neighbourhood: version A, neighbourhood_shortlist.csv (the k nearest passing C3 and not made, any chemistry:
the structure's metals with every one of its linkers).
Searches already in csd_check.csv are not repeated (delete the file to start again). Then rerun recommend.py.
"""
import argparse, csv, os, re, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "results" / "realised_hyp"
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--set", choices=["near_c3", "c3", "all", "isoreticular", "neighbourhood"], default="near_c3")
ap.add_argument("--max-hits", type=int, default=200)
ap.add_argument("--out", default="", help="output folder (default <stack>/results/realised_hyp); a separate folder keeps a run on other tables apart")
a = ap.parse_args()
if a.out:
    OUT = Path(a.out)

# ARC-MOF DB1 linker tokens (IRMOF-n numbering of Eddaoudi et al. 2002, IRMOF-20 of Rowsell and Yaghi 2005)
DB1_LINKERS = {
    "BDC": "[#8]~[#6](~[#8])c1ccc(cc1)[#6](~[#8])~[#8]",
    "irmof2": "[#8]~[#6](~[#8])c1ccc([#6](~[#8])~[#8])c(Br)c1",
    "irmof3": "[#8]~[#6](~[#8])c1ccc([#6](~[#8])~[#8])c([#7])c1",
    "irmof6": "[#8]~[#6](~[#8])c1ccc([#6](~[#8])~[#8])c2c1CC2",
    "irmof7": "[#8]~[#6](~[#8])c1ccc([#6](~[#8])~[#8])c2ccccc12",
    "irmof8": "[#8]~[#6](~[#8])c1ccc2cc([#6](~[#8])~[#8])ccc2c1",
    "irmof10": "[#8]~[#6](~[#8])c1ccc(cc1)-c1ccc(cc1)[#6](~[#8])~[#8]",
    "irmof12": "[#8]~[#6](~[#8])c1cc2CCc3cc([#6](~[#8])~[#8])cc4CCc(c1)c2c34",
    "irmof14": "[#8]~[#6](~[#8])c1cc2ccc3cc([#6](~[#8])~[#8])cc4ccc(c1)c2c34",
    "irmof16": "[#8]~[#6](~[#8])c1ccc(cc1)-c1ccc(cc1)-c1ccc(cc1)[#6](~[#8])~[#8]",
    "irmof20": "[#8]~[#6](~[#8])c1cc2sc([#6](~[#8])~[#8])cc2s1",
       "ADC": "[#8]~[#6](~[#8])C#C[#6](~[#8])~[#8]",   # acetylenedicarboxylate (mixed-linker DB1 names)
}


def to_smarts(linker):
    """MOFid linker SMILES (or a DB1 token) -> SMARTS that matches acid, anion and metal-bound carboxylate."""
    if "; " in linker:                                # mixed linkers: one SMARTS per linker, ";"-joined
        parts = [to_smarts(p) for p in linker.split("; ")]
        return None if any(p is None for p in parts) else ";".join(parts)
    if linker in DB1_LINKERS:
        return DB1_LINKERS[linker]
    if re.fullmatch(r"[A-Za-z0-9]+", linker):
        return None                                   # a DB1 token we have no structure for
    s = linker.replace("[O-]C(=O)", "[#8]~[#6](~[#8])").replace("C(=O)[O-]", "[#6](~[#8])~[#8]")
    s = s.replace("[O-]", "[#8]").replace("[CH]", "[#6]").replace("[C]", "[#6]").replace("[NH]", "[#7]").replace("[N]", "[#7]")
    # RDKit canonical order writes carboxylates as O=C([O-])...: any C=O becomes 'any bond' so acid, anion and bound forms match
    s = re.sub(r"(?<![\w\]])O=", "[#8]~", s).replace("=O", "~[#8]").replace("[N+]", "[#7]")
    s = re.sub(r"(?<=[\]\)])\[#8\]", "~[#8]", s.replace("([#8])", "(~[#8])"))   # bonds to former [O-] also any bond
    return s


FILE = {"isoreticular": "candidates_isoreticular.csv", "neighbourhood": "neighbourhood_shortlist.csv"}.get(a.set, "candidates.csv")
rows = list(csv.DictReader(open(OUT / FILE, newline="", encoding="utf-8")))
true = lambda v: str(v).strip().lower() == "true"
if a.set in ("near_c3", "isoreticular"):
    rows = [r for r in rows if true(r["C2_near"]) and true(r["C3"])]
elif a.set == "c3":
    rows = [r for r in rows if true(r["C3"])]
# the linker(s) searched with the metals: column csd_linker (the new linker, or the kept one for a node swap), else 'by'
lk = lambda r: r.get("csd_linker") or r.get("by") or ""
queries = sorted({(r["metals"], lk(r)) for r in rows if r["metals"] and lk(r)})   # "; "-joined = several linkers: one search, every linker must occur
# SMARTS per query: recommend.py's by_smarts (RDKit, H counts on the substituents) when present, else to_smarts()
QS = {(r["metals"], lk(r)): r.get("by_smarts") or to_smarts(lk(r)) for r in rows if r["metals"] and lk(r)}
done = {}
cc = OUT / "csd_check.csv"
if cc.exists():
    for r in csv.DictReader(open(cc, newline="", encoding="utf-8")):
        done[(r["metals"], r["linker"])] = r
# a search counts as done only if it ran with the same SMARTS (a changed query is searched again)
todo = [q for q in queries if q not in done or (done[q]["status"] == "searched" and done[q]["smarts"] != (QS.get(q) or ""))]
print(f"{len(rows):,} candidates in set '{a.set}' ({FILE}); {len(queries)} distinct metal + linker searches, {len(todo)} still to run", flush=True)

from ccdc.search import SubstructureSearch, SMARTSSubstructure

t0 = time.time()
local = OUT / "csd_hits_local.csv"
new_local = not local.exists()
with open(local, "a", newline="", encoding="utf-8") as fl:
    wl = csv.writer(fl)
    if new_local:
        wl.writerow(["metals", "linker", "refcode"])
    for i, (metals, linker) in enumerate(todo, 1):
        sm = QS.get((metals, linker)) or to_smarts(linker)
        if sm is None:
            done[(metals, linker)] = dict(metals=metals, linker=linker, smarts="", status="no structure for this name", csd_hits="")
            continue
        try:
            s = SubstructureSearch()
            for part in sm.split(";"):                 # several substructures (mixed linkers): a hit must contain all of them
                s.add_substructure(SMARTSSubstructure(part))
            s.settings.must_have_elements = metals.split(",")
            hits = s.search(max_hit_structures=a.max_hits)
            refs = sorted({h.identifier for h in hits})
            for rc in refs:
                wl.writerow([metals, linker, rc])
            done[(metals, linker)] = dict(metals=metals, linker=linker, smarts=sm, status="searched", csd_hits=len(refs))
        except Exception as e:  # a SMARTS the CSD parser refuses: recorded, not counted as 'not made'
            done[(metals, linker)] = dict(metals=metals, linker=linker, smarts=sm, status=f"error: {str(e)[:80]}", csd_hits="")
        print(f"  {i}/{len(todo)} {metals} {linker[:50]}: {done[(metals, linker)]['csd_hits']} hits "
              f"({time.time() - t0:.0f} s)", flush=True)
        with open(cc, "w", newline="", encoding="utf-8") as f:   # saved after every search, so Ctrl-C keeps what is done
            w = csv.DictWriter(f, fieldnames=["metals", "linker", "smarts", "status", "csd_hits"])
            w.writeheader(); w.writerows(done.values())

if not todo:
    print("nothing new to search")
st = [done[q] for q in queries]
srch = [d for d in st if d["status"] == "searched"]
print(f"searched {len(srch)} of {len(queries)}; with no CSD hit: {sum(int(d['csd_hits']) == 0 for d in srch)}; "
      f"not searchable: {len(st) - len(srch)}. Counts in {cc}; hit refcodes (local only) in {local}. Now rerun recommend.py.")
