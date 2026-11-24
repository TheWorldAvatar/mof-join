"""Extract the public experimental CIFs (QMOF relaxed structures, CoRE MOF 2019) for a CrystalNets run.

Usage (from the top folder; run_exp.sh calls it):
  python crystalnets_pilot/exp_cifs.py --qmof "$RAW/qmof_database/relaxed_structures.zip" \
      --core2019 "$RAW/Core_mof_2019.zip" --out crystalnets_pilot/work_exp

Writes work_exp/cifs/<source>/<entry>.cif and work_exp/manifest.csv (source, entry, build_net, mofid_net, cif),
the format run_crystalnets*.jl reads; build_net and mofid_net stay empty for experimental structures. Archives
inside the archive (zip or tar) are opened too. QMOF includes its hypothetical structures, so they get a net as
well. Both sources are public (CoRE MOF and QMOF are openly licensed); no CSD file is read.
"""
import argparse, csv, io, os, tarfile, zipfile

SOURCES = {"qmof": "QMOF_2025", "core2019": "CoRE MOF 2019"}  # source names as in the knowledge-graph export
ARCHIVE = (".zip", ".tar", ".tar.gz", ".tgz")


def walk(f, label):
    """Yield (member name, bytes) for every CIF in an archive, opening archives inside it."""
    if zipfile.is_zipfile(f):
        f.seek(0)
        with zipfile.ZipFile(f) as z:
            for n in z.namelist():
                if n.lower().endswith(".cif"):
                    yield n, z.read(n)
                elif n.lower().endswith(ARCHIVE):
                    yield from walk(io.BytesIO(z.read(n)), n)
        return
    f.seek(0)
    try:
        t = tarfile.open(fileobj=f, mode="r:*")
    except tarfile.TarError:
        print(f"  {label}: neither zip nor tar, skipped")
        return
    with t:
        for m in t:
            if not m.isfile():
                continue
            if m.name.lower().endswith(".cif"):
                yield m.name, t.extractfile(m).read()
            elif m.name.lower().endswith(ARCHIVE):
                yield from walk(io.BytesIO(t.extractfile(m).read()), m.name)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--qmof", help="qmof_database/relaxed_structures.zip")
    a.add_argument("--core2019", help="Core_mof_2019.zip")
    a.add_argument("--out", default="crystalnets_pilot/work_exp")
    o = a.parse_args()
    rows, seen = [], set()
    for key, path in (("qmof", o.qmof), ("core2019", o.core2019)):
        if not path:
            continue
        src, d = SOURCES[key], os.path.join(o.out, "cifs", key)
        os.makedirs(d, exist_ok=True)
        n = dup = skip = 0
        with open(path, "rb") as f:
            for member, data in walk(f, path):
                e = os.path.basename(member)[:-4]
                if "__MACOSX" in member or e.startswith("._") or "," in e or "\t" in e:
                    skip += 1
                    continue
                if (src, e) in seen:
                    dup += 1
                    continue
                seen.add((src, e))
                dst = os.path.join(d, e + ".cif")
                if not os.path.exists(dst):
                    with open(dst, "wb") as g:
                        g.write(data)
                rows.append((src, e, "", "", dst))
                n += 1
        print(f"{src}: {n:,} CIFs" + (f", {dup:,} repeated names skipped" if dup else "") +
              (f", {skip:,} other files skipped" if skip else ""))
    with open(os.path.join(o.out, "manifest.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source", "entry", "build_net", "mofid_net", "cif"])
        w.writerows(rows)
    print(f"wrote {len(rows):,} rows to {o.out}/manifest.csv")


if __name__ == "__main__":
    main()
