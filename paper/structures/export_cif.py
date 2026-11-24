"""Write CSD structures as CIFs for pictures, with guests and minor disorder removed.

Run with the CCDC python.exe (CSD licence: the CIFs stay on this machine, in structures/cif/):
  cd paper
  /mnt/d/CCDC/ccdc-software/csd-python-api/miniconda/python.exe "$(wslpath -w structures/export_cif.py)" QONQEQ IDIWIB MINVUA WIDQEG

For each refcode: keeps only the components that contain a metal (drops free solvent and other guests, as
csd/csd_pores.py does) and atoms with occupancy below 0.5 (the minor disorder part). Prints one line per refcode.
"""
import sys
from pathlib import Path
from ccdc import io

OUT = Path(__file__).resolve().parent / "cif"
OUT.mkdir(parents=True, exist_ok=True)


def key(a):
    c = a.coordinates
    return (a.label, None if c is None else tuple(round(x, 3) for x in c))


reader = io.EntryReader("CSD")
for ref in sys.argv[1:]:
    try:
        e = reader.entry(ref.upper()); cr = e.crystal; mol = cr.molecule
        guests = {key(a) for comp in mol.components if not any(x.is_metal for x in comp.atoms) for a in comp.atoms}
        drop = [a for a in mol.atoms if key(a) in guests or (a.occupancy is not None and a.occupancy < 0.5)]
        n_before = len(mol.atoms); mol.remove_atoms(drop); cr.molecule = mol
        with io.CrystalWriter(str(OUT / f"{ref.upper()}.cif")) as w:
            w.write(cr)
        print(f"{ref.upper()}: {e.chemical_name or ''} | {cr.spacegroup_symbol} | kept {n_before - len(drop)} of {n_before} atoms "
              f"| H atoms present: {any(a.atomic_symbol == 'H' for a in mol.atoms)} -> structures/cif/{ref.upper()}.cif")
    except Exception as exc:
        print(f"{ref}: failed ({exc})")
