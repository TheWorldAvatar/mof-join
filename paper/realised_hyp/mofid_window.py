"""MOFid v1 for the ARC-MOF structures near an anchor that have no MOFid chemistry in the tables, so that every structure within the 100 nearest has MOFid chemistry.

Of the 1,053 distinct structures in the 29 windows of nearest_k.csv, 659 have no MOFid SMILES in the frozen ARC-MOF
table or in records_export.csv (hMOF/DB5, but also Boyd-Woo/DB0, DB1 and experimental DB12 records). Without a MOFid
recommend.py classes them as "other chemistry" even when they are a linker variant of the anchor (hMOF 1002240 is
MIL-47(V) with BDC partly replaced by 3-propyl-2,6-NDC, read from its CIF).

Steps: (1) list the neighbours of the given anchors that lack chemistry; (2) pull their CIFs out of the public ARC-MOF
archive (identity/cif_facts.py's walker, as structures/arc_cif.py does) into structures/cif_window/; (3) run MOFid v1
(package `mofid`, snurr-group/mofid, installed from source: make init, set_paths.py, pip install .) on each CIF in a
subprocess with a timeout; (4) append to results/realised_hyp/mofid_window.csv (entry, smiles_nodes, smiles_linkers,
smiles, topology, mofid, status). recommend.py reads that file (--mofid-extra) and fills the missing chemistry before
the C2 step. Hypothetical and CoRE structures are public; nothing from the CSD passes through here. Resumable: entries
already in the output file are skipped.

    cd paper
    ~/.venvs/mof-descriptors/bin/python realised_hyp/mofid_window.py                 # JUMCOL + WIDQEG windows
    ~/.venvs/mof-descriptors/bin/python realised_hyp/mofid_window.py --all           # every anchor's window (659 CIFs)
"""
import argparse, csv, json, os, re, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STACK = HERE.parent
sys.path.insert(0, str(STACK))

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--stack", type=Path, default=STACK)
ap.add_argument("--zip", default="data/Raw_data/ARC_MOF.zip")
ap.add_argument("--refcodes", nargs="*", default=["JUMCOL", "WIDQEG"], help="anchors whose windows are done (default MIL-47(V))")
ap.add_argument("--all", action="store_true", help="every anchor in nearest_k.csv")
ap.add_argument("--cif-dir", type=Path, default=None, help="default <stack>/structures/cif_window")
ap.add_argument("--out", type=Path, default=None, help="default <stack>/results/realised_hyp/mofid_window.csv")
ap.add_argument("--timeout", type=int, default=600, help="seconds per CIF (Systre can hang)")
ap.add_argument("--python", default=sys.executable, help="python with the mofid package")
ap.add_argument("--prefix", nargs="*", default=[], help="also every ARC-MOF entry whose name starts with one of these, e.g. "
                "DB1-MIL47V (the DB1 names hide decorations: BDC_B_No4 is methyl-BDC), whether or not it is near an anchor")
ap.add_argument("--entries", nargs="*", default=[], help="also these ARC-MOF entries by name")
ap.add_argument("--list-only", action="store_true", help="only list what is missing")
a = ap.parse_args()
S = a.stack; B = S / "results/inputs_2026-10-27"; RH = S / "results/realised_hyp"
cif_dir = a.cif_dir or S / "structures/cif_window"; out = a.out or RH / "mofid_window.csv"
cif_dir.mkdir(parents=True, exist_ok=True)
t0 = time.time()
log = lambda m: print(f"[{time.time() - t0:6.0f} s] {m}", flush=True)
csv.field_size_limit(10 ** 9)

# ---- 1. neighbours without MOFid chemistry (same sources as recommend.py: records_export.csv, the frozen ARC-MOF table)
nn = list(csv.DictReader(open(RH / "nearest_k.csv", newline="")))
refs = sorted({r["refcode"] for r in nn}) if a.all else a.refcodes
names = {}
for r in nn:
    if r["refcode"] in refs:
        names.setdefault(r["neighbour"], set()).add(r["refcode"])
for e in a.entries:
    names.setdefault(e, set()).add("given")
have = set()
for r in csv.DictReader(open(S / "results/repro/hyp_identity/records_export.csv", newline="")):
    if r["source"] == "ARC_MOF 2025" and r["mofid"].split(" MOFid")[0].strip():
        e = r["rec"].rsplit("/", 1)[-1]
        if e in names:
            have.add(e)
with open(B / "arc_mof_exp_final.csv", newline="") as f:
    for row in csv.DictReader(f):
        if a.prefix and row["Name"].startswith(tuple(a.prefix)):
            names.setdefault(row["Name"], set()).add("prefix")
        if row["Name"] in names and row.get("smiles_linkers"):
            have.add(row["Name"])
done = {}
if out.exists():
    done = {r["entry"]: r for r in csv.DictReader(open(out, newline=""))}
missing = sorted(n for n in names if n not in have)
todo = [n for n in missing if n not in done]
log(f"anchors {', '.join(refs)}: {len(names)} distinct neighbours, {len(missing)} without MOFid chemistry "
    f"({', '.join(f'{p} {c}' for p, c in sorted(__import__('collections').Counter(n.split('-')[0] for n in missing).items()))}); "
    f"{len(done)} already in {out.name}, {len(todo)} to run")
if a.list_only or not todo:
    sys.exit(0)

# ---- 2. CIFs from the ARC-MOF archive (the matching rules of structures/arc_cif.py)
def cif_path(name):
    return cif_dir / (re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_") + ".cif")
need = {n for n in todo if not cif_path(n).exists()}
if need:
    from identity.cif_facts import files   # noqa: E402
    want, by_bare = {}, {}                                   # dict lookups: the archive has 280k members, the list can be long
    for name in need:
        m = re.match(r"^(DB\d+)-(.+)$", name)
        want[name] = (m.group(1), m.group(2)) if m else (None, name)
        by_bare.setdefault(want[name][1], []).append(name)
    found, n_seen = set(), 0
    for member, data in files(a.zip):
        n_seen += 1
        entry = re.sub(r"-\(id:\d+\)$", "", os.path.basename(member)[:-4])
        for name in ([entry] if entry in want else []) + by_bare.get(entry, []):
            db = want[name][0]
            if name in found or (entry != name and db is not None and db not in member.replace("\\", "/").split("/")):
                continue
            cif_path(name).write_bytes(data); found.add(name)
        if len(found) == len(want):
            break
    log(f"CIFs: {len(found)} of {len(need)} pulled from the archive ({n_seen:,} members read)")
    for name in need - found:
        log(f"  not found in the archive: {name}")

# ---- 3. MOFid v1 per CIF, in a subprocess with a timeout
RUN = ("import json, sys\nfrom mofid.run_mofid import cif2mofid\n"
       "print('@@' + json.dumps(cif2mofid(sys.argv[1], sys.argv[2])))\n")
cols = ["entry", "smiles_nodes", "smiles_linkers", "smiles", "topology", "mofid", "status", "seconds"]
new = not out.exists()
with open(out, "a", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols)
    if new:
        w.writeheader()
    for i, name in enumerate(todo, 1):
        p = cif_path(name)
        if not p.exists():
            w.writerow(dict(entry=name, status="no cif")); f.flush(); continue
        t1 = time.time()
        with tempfile.TemporaryDirectory(prefix="mofid_") as tmp:
            try:
                r = subprocess.run([a.python, "-c", RUN, str(p), tmp], capture_output=True, text=True, timeout=a.timeout)
                line = next((l for l in r.stdout.splitlines() if l.startswith("@@")), None)
                if r.returncode or line is None:
                    row = dict(entry=name, status="error: " + (r.stderr.strip().splitlines() or ["?"])[-1][:200])
                else:
                    d = json.loads(line[2:])
                    J = lambda v: ".".join(v) if isinstance(v, (list, tuple)) else (v or "")   # lists as "."-joined SMILES, not repr
                    row = dict(entry=name, smiles_nodes=J(d.get("smiles_nodes", "")), smiles_linkers=J(d.get("smiles_linkers", "")),
                               smiles=d.get("smiles", ""), topology=d.get("topology", ""), mofid=d.get("mofid", ""),
                               status="ok" if d.get("smiles_linkers") else "ok, no linkers")
            except subprocess.TimeoutExpired:
                row = dict(entry=name, status=f"timeout {a.timeout} s")
        row["seconds"] = f"{time.time() - t1:.0f}"
        w.writerow(row); f.flush()
        log(f"{i}/{len(todo)} {name}: {row['status']} ({row['seconds']} s)" + (f" {row.get('smiles_linkers', '')[:80]}" if row["status"].startswith("ok") else ""))
log(f"wrote {out}; now rerun recommend.py (it reads this file), functionalisation.py and the figure")
