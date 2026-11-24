#!/usr/bin/env python3
"""Real record names in the framework-id trace of Figure 4a.

release_ext/by_framework.py replaces every refcode the figure scripts read, also inside record names, by a code of the row's
framework, so the trace that fig2.py writes in the framework-id run names its records with that code ("QMOF (ABCDEF_FSR)").
This reads the code back as the refcode family, but only when the result is the trace of the refcode-join run row for row
(every column, every value): then the framework holds exactly the family's records and the names are the real ones. Otherwise
the trace is left as it is and the difference is reported. Counts only on screen; the trace files stay on this machine.

Run (run_by_framework.sh calls it before fig4.py):
    cd paper
    python3 release_ext/trace_names.py --family-trace results/figures_check_20261118/release/fig2/trace_HEBJAB.csv \
        --framework-trace results/figures_check_20261118/release_by_framework/fig2/trace_<code>.csv
"""
import argparse, collections, csv, re, sys
from pathlib import Path

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--family-trace", type=Path, required=True, help="trace of the refcode-join run (release/fig2/trace_<family>.csv)")
ap.add_argument("--framework-trace", type=Path, required=True, help="trace of the framework-id run (trace_<code>.csv), rewritten in place")
ap.add_argument("--family", default="HEBJAB")
a = ap.parse_args()
code = re.search(r"trace_([A-Z]{6})\.csv$", a.framework_trace.name)
if not code or not a.family_trace.exists() or not a.framework_trace.exists():
    sys.exit(f"trace_names: nothing to do (no framework code in {a.framework_trace.name}, or a trace is missing)")
code, fam = code.group(1), a.family.upper()[:6]
read = lambda p: list(csv.DictReader(open(p, newline="", encoding="utf-8")))
A, B = read(a.family_trace), read(a.framework_trace)
if not B:
    sys.exit("trace_names: the framework-id trace is empty")
common = [c for c in A[0] if c in B[0] and c != "label"] if A else []
back = lambda r: {c: (v.replace(code, fam) if c in common else v) for c, v in r.items()}
ka = collections.Counter(tuple(r[c] for c in common) for r in A)
kb = collections.Counter(tuple(back(r)[c] for c in common) for r in B)
if common and ka == kb:
    with open(a.framework_trace, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(B[0]))
        w.writeheader()
        for r in B:
            r2 = back(r)
            r2["family"] = r["family"]          # the code stays the trace's key; label already names the family
            w.writerow(r2)
    print(f"trace_names: {len(B)} rows, the same as the refcode-join trace; record names now read {fam}")
else:
    print(f"trace_names: NOT changed: {sum((ka - kb).values())} rows only in the refcode-join trace, "
          f"{sum((kb - ka).values())} only in the framework-id trace (the framework holds other records than the family)")
    sys.exit(1)                              # shows as a failed step in figures/fig4/run.sh; Fig. 4a then still names records by the code
