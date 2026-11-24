#!/usr/bin/env python3
"""The release tables keyed by the release's framework id instead of the CSD refcode, for the same figure code.

show the sources joined both ways, by CSD refcode family and through the release's framework id. The figure
scripts join the experimental sources on the refcode they read from each table (an exact refcode for the pore agreement,
its first six letters, the family, elsewhere). This writes a copy of the release tables in which every refcode those
scripts read is replaced by a code of the framework the release assigns that row's entry to (mofs.accepted_entries, read by
export_extras.py into entry_frameworks.csv). Run on this copy, the unchanged figure scripts join through the framework id:
rows of one framework join even when their refcode families differ, and rows of one family split over several frameworks
no longer join. The rows are the same in both versions: a row joins in the id version only if it had a refcode in the
family version; a row whose entry has no framework is left out of the joins (its refcode is made unreadable, "x-...").

The framework code is the framework id written in six capital letters (base 26), so it reads as a refcode and as its own
family. Which framework a row belongs to: the entry with that row's key in that source (the key column export_tables.py
writes from the entry's native key); WS24 has no key column, so its rows go by the refcode of its entries.

Writes <out>/ (the 13 tables, refcode columns replaced in the nine refcode-linked ones; the others are copied), with
by_framework_report.md (counts only), trace_family.txt (the framework code of refcode family HEBJAB, for the trace) and
family_codes.tsv (for HEBJAB and the well-known frameworks fig2.py names: the framework holding most of the family's CSD
entries, its code, and how many frameworks hold them; fig2.py --family-codes reads it) and framework_ids.txt (every
framework a row with a refcode reaches, the set Fig. 2 counts; for a database check of their origin category).
The tables hold CSD rows: they stay on this machine, never shared, like results/inputs_release_*/.

Run (run_by_framework.sh calls it):
    cd paper
    ~/.venvs/mof/bin/python release_ext/by_framework.py
"""
import argparse, collections, csv, re, shutil, sys, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--tables", type=Path, default=REPO / "results/inputs_release_20261118")
ap.add_argument("--frameworks", type=Path, default=None, help="entry_frameworks.csv (default <tables>/_extra/entry_frameworks.csv)")
ap.add_argument("--out", type=Path, default=REPO / "results/inputs_release_20261118_by_framework")
ap.add_argument("--trace", default="HEBJAB", help="refcode family whose framework code goes to trace_family.txt")
ap.add_argument("--families", default="FIQCEN,SAHYIK,RUBTAK",
                help="more refcode families for family_codes.tsv (fig2.py FAMOUS: HKUST-1, MOF-5, UiO-66)")
a = ap.parse_args()
FW = a.frameworks or a.tables / "_extra" / "entry_frameworks.csv"
csv.field_size_limit(sys.maxsize)
REFC = re.compile(r"^[A-Z]{6}(?:[0-9]{2})?$")
WHOLE = None
# file, release source, key column (None: by refcode), [(column, None = whole value | regex whose group 1 is the refcode)]
# The regexes are the ones the figure scripts use on those columns (fig2.py, coverage.py, agreement.py, fig3.py).
TABLES = [
    ("csd_final2.csv", "csd", "CSD refcode", [("CSD refcode", WHOLE)]),
    ("core2019final2.csv", "core2019", "filename_x", [("csd_refcode", WHOLE), ("filename_x", r"^([A-Za-z]{6}[0-9]{0,2})(?=_)")]),
    ("CR_CoRE_MOF_2025_merged_output2.csv", "core2025", "coreid", [("csd_refcode", WHOLE)]),
    ("qmoffinal.csv", "qmof", "qmof_id", [("name", r"^(?:core_)?([A-Za-z]{6}[0-9]{0,2})(?=_|$)"), ("csdrefcode", WHOLE)]),
    ("arc_mof_exp_final.csv", "arc", "Name", [("Name", r"^DB1[24]-([A-Za-z]{6}[0-9]{0,2})(?=_|$)")]),
    ("full_TSD_data_edited.csv", "mofsimplify", "CoRE_name", [("refcode", WHOLE)]),
    ("labels_WS24s_edited.csv", "ws24", None, [("refcode", WHOLE)]),
    ("SynMOF_A_cleaned_output.csv", "synmof", "filename", [("csd_refcode", WHOLE)]),
    ("bio_final.csv", "bio", "Refcode", [("Refcode", WHOLE)]),
]


def code(fid):
    """Framework id -> six capital letters (base 26), read by the figure scripts as a refcode and as its family."""
    n, s = int(fid), ""
    for _ in range(6):
        s = chr(65 + n % 26) + s
        n //= 26
    assert n == 0, fid
    return s


def refc(v):
    v = v.strip().upper()
    return v if REFC.match(v) else ""


t0 = time.time()
by_key, by_ref = {}, collections.defaultdict(set)
for r in csv.DictReader(open(FW, newline="", encoding="utf-8")):
    if r["framework_id"]:
        by_key.setdefault((r["source"], r["native_key"].strip()), r["framework_id"])
        if r["refcode"]:
            by_ref[(r["source"], r["refcode"])].add(r["framework_id"])
a.out.mkdir(parents=True, exist_ok=True)
L = [f"# Release tables keyed by framework id: counts ({time.strftime('%d %b %Y %H:%M')})", "",
     f"From {a.tables} and {FW.name}; written by release_ext/by_framework.py. Counts only.", "",
     "| table | rows | rows with a refcode | of which in a framework | left out (no framework) | refcode families | frameworks | framework found by |",
     "|---|---:|---:|---:|---:|---:|---:|---|"]
FAMS = [a.trace] + [f for f in a.families.split(",") if f and f != a.trace]
fam_fw = collections.defaultdict(collections.Counter)   # refcode family -> frameworks of its CSD entries
trace_fw = fam_fw[a.trace]
done, all_fw = set(), set()
for f, src, keycol, cols in TABLES:
    p = a.tables / f
    if not p.exists():
        L.append(f"| {f} | not found |  |  |  |  |  |  |")
        continue
    done.add(f)
    rows = with_ref = in_fw = 0
    fams, fws, how = set(), set(), collections.Counter()
    with open(p, newline="", encoding="utf-8-sig") as fh, open(a.out / f, "w", newline="", encoding="utf-8") as out:
        rd, w = csv.reader(fh), csv.writer(out)
        head = next(rd)
        w.writerow(head)
        ki = head.index(keycol) if keycol else None
        cx = [(head.index(c), re.compile(rx) if rx else None) for c, rx in cols if c in head]
        for row in rd:
            rows += 1
            refs = []
            for i, rx in cx:
                v = row[i] if i < len(row) else ""
                if rx is None:
                    if v.strip():
                        refs.append((i, None, refc(v)))
                else:
                    m = rx.match(v)
                    if m:
                        refs.append((i, m, m.group(1).upper()))
            refs = [x for x in refs if x[2] or x[1] is None]
            if not refs:
                w.writerow(row)
                continue
            fid = by_key.get((src, row[ki].strip())) if ki is not None else None
            if fid:
                how["entry key"] += 1
            elif ki is None:
                cand = set().union(*[by_ref.get((src, r), set()) for _i, _m, r in refs if r])
                fid = min(cand, key=int) if len(cand) == 1 else None
                if fid:
                    how["refcode of the source's entry"] += 1
            if any(r for _i, _m, r in refs):
                with_ref += 1
                fams.update(r[:6] for _i, _m, r in refs if r)
                if src == "csd" and fid:
                    for f6 in {r[:6] for _i, _m, r in refs if r} & set(FAMS):
                        fam_fw[f6][fid] += 1
            for i, m, r in refs:
                v, rep = row[i], (code(fid) if (fid and r) else None)
                if m is None:     # whole value: the framework code, else made unreadable as a refcode
                    row[i] = rep or ("x-" + v.strip())
                else:             # refcode inside a name: only that part is replaced
                    row[i] = v[:m.start(1)] + (rep or "x-" + m.group(1)) + v[m.end(1):]
            if fid and any(r for _i, _m, r in refs):
                in_fw += 1
                fws.add(fid)
            w.writerow(row)
    all_fw |= fws
    L.append(f"| {f} | {rows:,} | {with_ref:,} | {in_fw:,} | {with_ref - in_fw:,} | {len(fams):,} | {len(fws):,} | "
             f"{', '.join(f'{k} {v:,}' for k, v in how.items()) or '-'} |")
    print(f"[{time.time() - t0:5.0f} s] {f}: {rows:,} rows, {in_fw:,} keyed by framework", flush=True)
for p in sorted(a.tables.glob("*.csv")):
    if p.name not in done:
        shutil.copyfile(p, a.out / p.name)
fam = code(trace_fw.most_common(1)[0][0]) if trace_fw else a.trace
(a.out / "trace_family.txt").write_text(fam + "\n")
(a.out / "framework_ids.txt").write_text("".join(f"{x}\n" for x in sorted(all_fw, key=int)))
with open(a.out / "family_codes.tsv", "w", newline="", encoding="utf-8") as fc:
    fc.write("family\tcode\tframework_id\tframeworks\n")
    for f6 in FAMS:
        if fam_fw[f6]:
            top = fam_fw[f6].most_common(1)[0][0]
            fc.write(f"{f6}\t{code(top)}\t{top}\t{len(fam_fw[f6])}\n")
L += ["", f"Trace: refcode family {a.trace} -> the framework most of its CSD entries are in "
      f"({len(trace_fw)} framework(s) hold its CSD entries)." if trace_fw else f"Trace: no framework found for {a.trace}; kept as is.", "",
      f"Frameworks reached by rows with a refcode, all tables together: {len(all_fw):,} (framework_ids.txt).", "",
      "Frameworks holding the CSD entries of each family in family_codes.tsv: "
      + ", ".join(f"{f6} {len(fam_fw[f6])}" for f6 in FAMS) + ".", "",
      "Other tables copied unchanged: " + ", ".join(sorted(p.name for p in a.tables.glob("*.csv") if p.name not in done)), ""]
(a.out / "by_framework_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print(f"done in {time.time() - t0:.0f} s: {a.out}/ (report by_framework_report.md)")
