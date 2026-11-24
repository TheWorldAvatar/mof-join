"""Draw a random sample of hypothetical CIFs (ARC-MOF, Boyd-Woo) whose entry name carries the build net.

Usage (from the top folder):
  python crystalnets_pilot/sample_cifs.py --arc "$RAW/ARC_MOF.zip" \
      --bw "$RAW/tobassco/tobassco_MOF_database.tar.gz" --n 1000 --out crystalnets_pilot/work

Writes work/cifs/<source>/<entry>.cif and work/manifest.csv (source, entry, build_net, mofid_net, cif).
MOFid nets come from results/repro/hyp_identity/records_export.csv (hypothetical sources are public data).
"""
import argparse, csv, os, random, re, sys, tarfile, zipfile

csv.field_size_limit(sys.maxsize)

def build_net(name):
    m = re.search(r"_([a-z]{3}(?:-[a-z0-9]+)?)(?:[._]sym|$|\.cif)", name)
    return m.group(1) if m else ""

def mofid_net(mofid):
    m = re.search(r"MOFid-v1\.([^.;\s]+)", mofid or "")
    return m.group(1) if m else ""

def entry_of(path):
    b = os.path.basename(path)
    return b[:-4] if b.lower().endswith(".cif") else b

def load_mofid(records, source):
    out = {}
    with open(records, newline="") as f:
        for r in csv.DictReader(f):
            if r["source"] == source:
                out[r["rec"].rsplit("/", 1)[-1]] = mofid_net(r["mofid"])
    return out

def pick(names, mofids, n, rng):
    ok = [p for p in names if build_net(entry_of(p)) and entry_of(p) in mofids]
    print(f"  {len(names):,} CIFs, {len(ok):,} with a build net in the name and a record in the KG export")
    return rng.sample(ok, min(n, len(ok)))

def main():
    a = argparse.ArgumentParser()
    a.add_argument("--arc", default=""); a.add_argument("--bw", required=True)
    a.add_argument("--records", default="results/repro/hyp_identity/records_export.csv")
    a.add_argument("--n", type=int, default=1000); a.add_argument("--seed", type=int, default=0)
    a.add_argument("--out", default="crystalnets_pilot/work")
    a.add_argument("--all", action="store_true", help="take every eligible Boyd-Woo CIF (n ignored)")
    o = a.parse_args(); rng = random.Random(o.seed); rows = []

    if o.arc:
      print("ARC-MOF")
      mof = load_mofid(o.records, "ARC_MOF 2025")
      with zipfile.ZipFile(o.arc) as z:
          names = [n for n in z.namelist() if n.lower().endswith(".cif")]
          d = os.path.join(o.out, "cifs", "arcmof"); os.makedirs(d, exist_ok=True)
          for p in pick(names, mof, o.n, rng):
              e = entry_of(p); dst = os.path.join(d, e + ".cif")
              with z.open(p) as src, open(dst, "wb") as f: f.write(src.read())
              rows.append(("ARC-MOF", e, build_net(e), mof[e], dst))

    print("Boyd-Woo (two passes over the tar.gz)")
    mof = load_mofid(o.records, "Boyd-Woo")
    with tarfile.open(o.bw, "r:gz") as t:
        names = [m.name for m in t if m.isfile() and m.name.lower().endswith(".cif")]
    want = set(pick(names, mof, 10**9 if o.all else o.n, rng))
    d = os.path.join(o.out, "cifs", "boydwoo"); os.makedirs(d, exist_ok=True)
    with tarfile.open(o.bw, "r:gz") as t:
        for m in t:
            if m.name in want:
                e = entry_of(m.name); dst = os.path.join(d, e + ".cif")
                with t.extractfile(m) as src, open(dst, "wb") as f: f.write(src.read())
                rows.append(("Boyd-Woo", e, build_net(e), mof[e], dst))

    with open(os.path.join(o.out, "manifest.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["source", "entry", "build_net", "mofid_net", "cif"]); w.writerows(rows)
    print(f"wrote {len(rows):,} CIFs and {o.out}/manifest.csv")

if __name__ == "__main__":
    main()
