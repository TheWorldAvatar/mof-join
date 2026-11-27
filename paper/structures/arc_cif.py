"""Pull named structures out of the public ARC-MOF archive so render_mof.py can draw them.

    cd paper
    python3 structures/arc_cif.py --zip "<ARC_MOF.zip>" DB5-hypotheticalMOF_1000004_0_0_3_9_9_7
    python3 structures/render_mof.py structures/cif/DB5_hypotheticalMOF_1000004_0_0_3_9_9_7.cif --width 42 --depth 2
With no names, the script reads results/figures_redraw/fig6/selected.json (written by figures/fig6/run.sh) and takes the
picks of other chemistry (no linker to draw); --render then runs render_mof.py on each extracted CIF (xyzrender venv):
    python3 structures/arc_cif.py --zip "<ARC_MOF.zip>" --render

ARC_MOF.zip holds tar.gz parts, one per database, so the archive is streamed with identity/cif_facts.py's walker
(the same code that built results/identity/facts). A member matches an ARC-MOF Name when its file name without .cif
(and without MOFX-DB's "-(id:N)" suffix) equals the Name or the Name without its "DBn-" prefix; when the prefix is
stripped, the member's path must also mention that DBn. Stops once every name is found. Writes
structures/cif/<Name with [^A-Za-z0-9] -> _>.cif, the stem fig5.py expects (results/structures/<stem>_hofmann.png).
Hypothetical structures are public; nothing from the CSD passes through here.
"""
import argparse, io, os, re, sys, tarfile, zipfile
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent


# CIF readers for an archive (zip or tar, with archives inside) or a folder
def kind(name):
    n = name.lower()
    return "zip" if n.endswith(".zip") else "tar" if n.endswith((".tar", ".tar.gz", ".tgz")) else ""


def walk(f, name):
    """Yield (member name, bytes) for every CIF in an archive, opening archives inside it.
    Tar files are streamed, so the large tar.gz parts inside ARC_MOF.zip are never held in memory."""
    if kind(name) == "zip":
        with zipfile.ZipFile(f) as z:
            for n in z.namelist():
                if n.lower().endswith(".cif"):
                    yield n, z.read(n)
                elif kind(n) == "zip":
                    yield from walk(io.BytesIO(z.read(n)), n)
                elif kind(n) == "tar":
                    with z.open(n) as inner:
                        yield from walk(inner, n)
        return
    with tarfile.open(fileobj=f, mode="r|*") as t:
        for m in t:
            if not m.isfile():
                continue
            if m.name.lower().endswith(".cif"):
                yield m.name, t.extractfile(m).read()
            elif kind(m.name):
                yield from walk(io.BytesIO(t.extractfile(m).read()), m.name)


def files(path):
    if os.path.isdir(path):
        for root, _, names in os.walk(path):
            for n in sorted(names):
                if n.lower().endswith(".cif"):
                    with open(os.path.join(root, n), "rb") as f:
                        yield os.path.relpath(os.path.join(root, n), path), f.read()
    else:
        with open(path, "rb") as f:
            yield from walk(f, path if kind(path) else path + ".tar")

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("names", nargs="*", help="ARC-MOF Name values (default: the other-chemistry picks in selected.json)")
ap.add_argument("--render", action="store_true", help="run structures/render_mof.py on each extracted CIF")
ap.add_argument("--zip", required=True, help="ARC_MOF.zip (the ARC-MOF download)")
ap.add_argument("--out", type=Path, default=KIT / "structures/cif")
a = ap.parse_args()
a.out.mkdir(parents=True, exist_ok=True)
if not a.names:
    import json
    sel = KIT / "results/figures_redraw/fig6/selected.json"
    a.names = [d["entry"] for d in json.loads(sel.read_text(encoding="utf-8")) if d.get("kind") == "other"] if sel.exists() else []
    print(f"from selected.json: {a.names or 'nothing to extract (both picks are linker variants)'}")
    if not a.names:
        sys.exit(0)
want = {}
for name in a.names:
    m = re.match(r"^(DB\d+)-(.+)$", name)
    want[name] = (m.group(1), m.group(2)) if m else (None, name)
found, n_seen = {}, 0
for member, data in files(a.zip):
    n_seen += 1
    entry = re.sub(r"-\(id:\d+\)$", "", os.path.basename(member)[:-4])
    for name, (db, bare) in want.items():
        if name in found:
            continue
        if entry == name or (entry == bare and (db is None or db in member.replace("\\", "/").split("/"))):
            dst = a.out / (re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_") + ".cif")
            dst.write_bytes(data); found[name] = member
            print(f"{name}: {member} -> {dst}", flush=True)
    if len(found) == len(want):
        break
for name in want:
    if name not in found:
        print(f"{name}: not found ({n_seen:,} CIFs read)")
if a.render and found:
    import subprocess
    py = Path(os.environ.get("XYZRENDER_PYTHON", sys.executable))   # a Python with xyzrender and hofmann
    cifs = [str(a.out / (re.sub(r"[^A-Za-z0-9]+", "_", n).strip("_") + ".cif")) for n in found]
    subprocess.run([str(py) if py.exists() else sys.executable, str(KIT / "structures/render_mof.py"), *cifs, "--width", "42", "--depth", "2"], check=False)
