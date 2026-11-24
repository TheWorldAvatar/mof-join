"""Recompute CSD pore sizes for the candidate refcodes, with guests and disorder removed.

Run with the CCDC python.exe (see run_pore_check.sh). Reads out/candidates.csv from
pick_candidates.sql and, for each refcode, runs the CSD pore analyser on:
  asis      the CSD crystal as stored
  noguest   only components that contain a metal (drops free solvent and other guests)
  major     noguest, then atoms with occupancy < 0.5 removed (crude major-disorder part)
Per-refcode results go to out/pores.csv and CIFs of each variant to out/cif/; both stay
on this machine (CCDC licence). Only aggregates per stratum are printed.
"""
import csv
import statistics
import sys
import time
from pathlib import Path

from ccdc import io
from ccdc.descriptors import CrystalDescriptors

OUT = Path(__file__).resolve().parent / "out"
CIF = OUT / "cif"
CIF.mkdir(parents=True, exist_ok=True)


def atom_key(a):
    c = a.coordinates
    return (a.label, None if c is None else tuple(round(x, 3) for x in c))


def variant(crystal, kind):
    """Return a copy of crystal with guests (and minor disorder) removed, plus counts."""
    mol = crystal.molecule
    comps = mol.components
    guest_keys = set()
    n_guest = 0
    for comp in comps:
        if not any(a.is_metal for a in comp.atoms):
            n_guest += 1
            guest_keys.update(atom_key(a) for a in comp.atoms)
    drop = [a for a in mol.atoms if atom_key(a) in guest_keys]
    if kind == "major":
        drop += [a for a in mol.atoms if atom_key(a) not in guest_keys
                 and a.occupancy is not None and a.occupancy < 0.5]
    mol.remove_atoms(drop)
    new = crystal.copy() if hasattr(crystal, "copy") else crystal
    new.molecule = mol
    return new, len(comps), n_guest, len(drop)


def pores(crystal):
    pa = CrystalDescriptors.PoreAnalyser(crystal)
    return pa.pore_limiting_diameter, pa.max_pore_diameter


def main():
    cands = list(csv.DictReader(open(OUT / "candidates.csv", newline="")))
    reader = io.EntryReader("CSD")
    rows = []
    for c in cands:
        ref = c["refcode"]
        row = dict(c)
        t0 = time.time()
        try:
            entry = reader.entry(ref)
            cryst = entry.crystal
            row.update(has_3d=entry.has_3d_structure, has_disorder=entry.has_disorder,
                       r_factor=entry.r_factor, n_partial_occ=sum(
                           1 for a in cryst.molecule.atoms if a.occupancy is not None and a.occupancy < 1),
                       n_no_coords=sum(1 for a in cryst.molecule.atoms if a.coordinates is None))
            row["pld_asis"], row["maxpd_asis"] = pores(cryst)
            for kind in ("noguest", "major"):
                v, ncomp, nguest, ndrop = variant(entry.crystal, kind)
                row["n_components"], row["n_guest_components"] = ncomp, nguest
                row[f"n_dropped_{kind}"] = ndrop
                row[f"pld_{kind}"], row[f"maxpd_{kind}"] = pores(v)
                with io.CrystalWriter(str(CIF / f"{ref}_{kind}.cif")) as w:
                    w.write(v)
            with io.CrystalWriter(str(CIF / f"{ref}_asis.cif")) as w:
                w.write(entry.crystal)
        except Exception as exc:  # keep going; record the error locally
            row["error"] = f"{type(exc).__name__}: {exc}"
        row["seconds"] = round(time.time() - t0, 1)
        rows.append(row)
        print(f"{len(rows)}/{len(cands)} done ({row['stratum']}){' ERROR' if 'error' in row else ''}", flush=True)

    fields = sorted({k for r in rows for k in r}, key=lambda k: (k not in cands[0], k))
    with open(OUT / "pores.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    # Aggregates only below.
    def med(xs):
        xs = [x for x in xs if x is not None]
        return f"{statistics.median(xs):+.2f}" if xs else "n/a"

    print("\nstratum  n  errors  disordered  with_guests  median(asis-CSDtable)  median(CoRE19-asis)  "
          "median(noguest-asis)  median(major-asis)  median(CoRE19-major)")
    for s in ("gap", "both", "control"):
        rs = [r for r in rows if r["stratum"] == s]
        ok = [r for r in rs if "error" not in r]
        f = lambda r, k: float(r[k]) if r.get(k) not in (None, "") else None
        d = lambda r, a, b: None if f(r, a) is None or f(r, b) is None else f(r, a) - f(r, b)
        print(f"{s:8} {len(rs):2} {len(rs) - len(ok):6} {sum(bool(r['has_disorder']) for r in ok):10} "
              f"{sum(r.get('n_guest_components', 0) > 0 for r in ok):12} "
              f"{med(d(r, 'pld_asis', 'pld_csd') for r in ok):>22} {med(d(r, 'pld_core2019', 'pld_asis') for r in ok):>20} "
              f"{med(d(r, 'pld_noguest', 'pld_asis') for r in ok):>21} {med(d(r, 'pld_major', 'pld_asis') for r in ok):>19} "
              f"{med(d(r, 'pld_core2019', 'pld_major') for r in ok):>20}")
    print(f"\nper-refcode results: {OUT / 'pores.csv'} (local only)")


if __name__ == "__main__":
    sys.exit(main())
