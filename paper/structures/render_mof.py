"""Pictures of a framework looking down its channels, with hofmann (metal polyhedra) and xyzrender (tubes).

  cd paper
  ~/.venvs/xyzrender/bin/python structures/render_mof.py structures/cif/*.cif

For each CIF: the view runs down the shortest cell axis (the rod / channel axis for MIL-53 and MIL-47; pass
--axis a|b|c to choose), with the cell repeated so the picture is at least --width A across. Writes
results/structures/<name>_hofmann.png/.pdf (metal coordination polyhedra, ball-and-stick linkers) and
<name>_xyzrender.png/.svg (tube style). Needs: pip install "xyzrender[cif]" hofmann (ase comes with xyzrender[cif]).
Hydrogen atoms are left out (--keep-h to show them): the CSD export has none for the Imma entries, so this keeps the
four pictures alike. In the hofmann picture, metals that lost part of their coordination at the edge of the block
and loose fragments (a lone O or OH) are removed, so only whole octahedra and the linkers on them are drawn.
CIFs exported from the CSD stay on this machine; the pictures are figures and can be shared.
"""
import argparse, math, shutil, subprocess, sys, warnings
from pathlib import Path
import numpy as np
from ase.io import read
from ase.neighborlist import NeighborList, natural_cutoffs
from scipy.sparse.csgraph import connected_components

warnings.filterwarnings("ignore", module="ase")     # ase's notes on CIF settings and merged duplicate sites

KIT = Path(__file__).resolve().parent.parent
METALS = {"Al", "Cr", "V", "Fe", "Ga", "Sc", "In", "Ti", "Zr", "Zn", "Cu", "Co", "Ni", "Mg", "Mn", "Cd", "Hf", "Ce"}
# polyhedron colours from viridis, one per metal (others take hofmann's element colour)
POLY = {"Al": "#7ad151", "Cr": "#22a884", "V": "#414487", "Fe": "#fde725", "Ga": "#2a788e", "Sc": "#bddf26", "Zr": "#3b528b"}


def tidy(sc, metals):
    """Drop metals with fewer O/N neighbours than the best-coordinated metal, then every fragment without a metal."""
    nl = NeighborList(natural_cutoffs(sc, mult=1.15), self_interaction=False, bothways=True); nl.update(sc)
    sym = np.array(sc.get_chemical_symbols())
    cn = {i: sum(sym[j] in ("O", "N") for j in nl.get_neighbors(i)[0]) for i in range(len(sc)) if sym[i] in metals}
    if not cn: return sc
    full = max(cn.values()); sc = sc[[i for i in range(len(sc)) if cn.get(i, full) == full]]
    nl = NeighborList(natural_cutoffs(sc, mult=1.15), self_interaction=False, bothways=True); nl.update(sc)
    _, lab = connected_components(nl.get_connectivity_matrix(sparse=True), directed=False)
    keep = set(lab[np.isin(sc.get_chemical_symbols(), list(metals))])
    return sc[[i for i in range(len(sc)) if lab[i] in keep]]

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("cifs", nargs="+"); ap.add_argument("--out", default=str(KIT / "results" / "structures"))
ap.add_argument("--axis", choices=["a", "b", "c"], help="view direction (default: the shortest cell axis)")
ap.add_argument("--width", type=float, default=30.0, help="minimum picture width in A (sets the repeats)")
ap.add_argument("--depth", type=int, default=3, help="repeats along the view axis")
ap.add_argument("--keep-h", action="store_true", help="draw hydrogen atoms")
a = ap.parse_args(); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

for cif in map(Path, a.cifs):
    name = cif.stem
    atoms = read(cif)
    if not a.keep_h: del atoms[[i for i, s in enumerate(atoms.get_chemical_symbols()) if s == "H"]]
    L = atoms.cell.lengths(); k = "abc".index(a.axis) if a.axis else int(np.argmin(L))
    reps = [a.depth if i == k else max(1, math.ceil(a.width / L[i])) for i in range(3)]
    metals = sorted(set(atoms.get_chemical_symbols()) & METALS)
    print(f"{name}: {len(atoms)} atoms, cell {L[0]:.2f} {L[1]:.2f} {L[2]:.2f} A, looking down {'abc'[k]}, repeats {reps}, metals {metals}")

    # hofmann: metal coordination polyhedra (the rods) and the linkers as balls and sticks
    try:
        import hofmann
        sc = atoms.repeat(reps); sc.pbc = False      # a finite block: no bonds wrapped across the cell
        n0 = len(sc); sc = tidy(sc, set(metals)); print(f"  hofmann block: {len(sc)} of {n0} atoms kept (edges tidied)")
        scene = hofmann.from_ase(sc, polyhedra=[hofmann.PolyhedronSpec(centre=m, colour=POLY.get(m), alpha=0.85, hide_centre=True)
                                                for m in metals])
        up = atoms.cell[(k + 1) % 3] / np.linalg.norm(atoms.cell[(k + 1) % 3])
        scene.view = hofmann.ViewState(centre=sc.positions.mean(0)).look_along(atoms.cell[k], up=up)
        for ext in ("png", "pdf"):
            scene.render_mpl(out / f"{name}_hofmann.{ext}", figsize=(6, 6), dpi=300, background="white")
        print(f"  hofmann -> {out / (name + '_hofmann.png')}")
    except Exception as e:
        print(f"  hofmann failed: {e}")

    # xyzrender: tube style, same direction and repeats
    exe = Path(sys.executable).with_name("xyzrender")    # this venv's xyzrender (has ase), not another one on PATH
    exe = str(exe) if exe.exists() else shutil.which("xyzrender")
    hkl = "".join("1" if i == k else "0" for i in range(3))
    for ext in ("png", "svg"):
        cmd = [exe, str(cif), "--cell", "--no-ghosts", "--no-axes", "--axis", hkl, "--supercell", *map(str, reps),
               "--config", "tube", "-S", "1600", "-o", str(out / f"{name}_xyzrender.{ext}")] + ([] if a.keep_h else ["--no-hy"])
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            print(f"  xyzrender failed: {r.stderr.strip()[-300:]}"); break
    else:
        print(f"  xyzrender -> {out / (name + '_xyzrender.png')}")
