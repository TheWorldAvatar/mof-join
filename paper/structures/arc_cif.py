"""Pull named structures out of the public ARC-MOF archive so render_mof.py can draw them.

    cd paper
    ~/.venvs/mof/bin/python structures/arc_cif.py --zip "<ARC_MOF.zip>" DB5-hypotheticalMOF_1000004_0_0_3_9_9_7
    ~/.venvs/xyzrender/bin/python structures/render_mof.py structures/cif/DB5_hypotheticalMOF_1000004_0_0_3_9_9_7.cif --width 42 --depth 2
With no names, the script reads paper_figures/fig6/selected.json (written by fig6.py) and takes the
picks of other chemistry (no linker to draw); --render then runs render_mof.py on each extracted CIF (xyzrender venv):
    ~/.venvs/mof/bin/python structures/arc_cif.py --zip "<ARC_MOF.zip>" --render

ARC_MOF.zip holds tar.gz parts, one per database, so the archive is streamed with identity/cif_facts.py's walker
(the same code that built results/identity/facts). A member matches an ARC-MOF Name when its file name without .cif
(and without MOFX-DB's "-(id:N)" suffix) equals the Name or the Name without its "DBn-" prefix; when the prefix is
stripped, the member's path must also mention that DBn. Stops once every name is found. Writes
structures/cif/<Name with [^A-Za-z0-9] -> _>.cif, the stem fig5.py expects (results/structures/<stem>_hofmann.png).
Hypothetical structures are public; nothing from the CSD passes through here.
"""
import argparse, os, re, sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT))
from identity.cif_facts import files   # noqa: E402

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("names", nargs="*", help="ARC-MOF Name values (default: the other-chemistry picks in selected.json)")
ap.add_argument("--render", action="store_true", help="run structures/render_mof.py on each extracted CIF")
ap.add_argument("--zip", required=True, help="ARC_MOF.zip (the ARC-MOF download)")
ap.add_argument("--out", type=Path, default=KIT / "structures/cif")
a = ap.parse_args()
a.out.mkdir(parents=True, exist_ok=True)
if not a.names:
    import json
    sel = KIT / "paper_figures/fig6/selected.json"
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
    py = Path.home() / ".venvs/xyzrender/bin/python"
    cifs = [str(a.out / (re.sub(r"[^A-Za-z0-9]+", "_", n).strip("_") + ".cif")) for n in found]
    subprocess.run([str(py) if py.exists() else sys.executable, str(KIT / "structures/render_mof.py"), *cifs, "--width", "42", "--depth", "2"], check=False)
