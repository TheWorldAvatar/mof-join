#!/usr/bin/env python3
"""MOFid strings for the figures from the release's MOFid runs (no database).

The MOFid strings come from the MOFid runs of the joined database. This writes them
in the two shapes the figure code already reads, so the code only takes another path:

  records_export.csv   like results/repro/hyp_identity/records_export.csv. Read by realised_hyp.py and recommend.py
                       (--mofid): the MOFid tier of section 2.5 and the chemistry of the candidates.
  fig2_identity.csv    like results/repro/fig2_identity/fig2_identity.csv. Read by fig5/shares.py (--identity): the
                       Figure 5 metals and the hypotheticals whose MOFid matches an experimental structure.

Entries = the rows of the release tables the paper uses (results/inputs_release_20261118), each with the MOFid run that
release_ext/export_extras.py found for it (_extra/mofid_entries.csv): CSD (csd_final2.csv), CoRE MOF 2019, QMOF,
ARC-MOF (arc_mof_exp_final.csv), Boyd-Woo (tobassco_final.csv) and the ToBaCCo part of MOF-X DB (tobacco_final3.csv).
The release has no MOFid runs for CoRE MOF 2025; its CSD-derived structures are CSD entries here. Source labels and entry
names follow our identity tables (results/identity/records.csv), so CoRE MOF 2019, QMOF, ARC-MOF, Boyd-Woo and MOF-X DB
records meet them (MOF-X DB by ToBaCCo name, the others by the database's key without ".cif"); CSD entries are named by
refcode (our identity tables name the CSD MOF Collection files otherwise, and nothing joins them by name). Experimental as in
realised_hyp.py: CSD and CoRE MOF 2019 entries, ARC-MOF DB12/DB14 entries, and QMOF entries with info.synthesized true.
MOFid string = "<node and linker SMILES> MOFid-v1.<net>.cat<n>", from the run's nodes, linkers, topology and cat.

Writes release_inputs_report.md (counts only); the CSVs hold CSD refcodes and stay on this machine.

Run (release_ext/run_mofid_release.sh calls it):
    cd paper
    python3 release_ext/release_inputs.py
"""
import argparse, collections, csv, re, sys, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--tables", type=Path, default=REPO / "results/inputs_release_20261118")
ap.add_argument("--extra", type=Path, default=None, help="export_extras.py output (default <tables>/_extra)")
a = ap.parse_args()
X = a.extra or a.tables / "_extra"
csv.field_size_limit(sys.maxsize)
t0 = time.time()
BAD = re.compile(r"UNKNOWN|ERROR|NA\b|MISMATCH")
noext = lambda k: re.sub(r"\.cif$", "", k.strip())

# source -> (label, table, key column); entry name and experimental flag per table row
TABLES = {"csd": ("CSD MOF Collection", "csd_final2.csv", "CSD refcode"),
          "core2019": ("CoRE MOF 2019", "core2019final2.csv", "filename_x"),
          "qmof": ("QMOF_2025", "qmoffinal.csv", "qmof_id"),
          "arc": ("ARC_MOF 2025", "arc_mof_exp_final.csv", "Name"),
          "boyd": ("Boyd-Woo", "tobassco_final.csv", "MOFname"),
          "mofxdb": ("MOFx-DB Tobacco", "tobacco_final3.csv", "id")}
want = {}   # (source, native key) -> (entry name, experimental)
n = collections.Counter()
for src, (lab, f, col) in TABLES.items():
    with open(a.tables / f, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            k = (r.get(col) or "").strip()
            if not k or (src, k) in want:
                continue
            if src == "mofxdb":
                entry, exp = (r.get("name") or "").strip() or k, False
            elif src == "qmof":
                entry, exp = k, str(r.get("info.synthesized", "")).strip().upper() == "TRUE"
            elif src == "arc":
                entry = noext(k); exp = entry.startswith(("DB12-", "DB14-"))
            else:
                entry, exp = noext(k), src in ("csd", "core2019")
            want[(src, k)] = (entry, exp)
            n[(lab, "table rows")] += 1

REC = ["rec", "source", "refkey", "exp", "topo", "mofid", "fullhash", "csd_metals", "csd_net", "csd_cat", "csd_linkers"]
seen = set()
with open(X / "mofid_entries.csv", newline="", encoding="utf-8") as fh, \
        open(X / "records_export.csv", "w", newline="", encoding="utf-8") as f1, \
        open(X / "fig2_identity.csv", "w", newline="", encoding="utf-8") as f2:
    w1, w2 = csv.writer(f1), csv.writer(f2)
    w1.writerow(REC)
    w2.writerow(["mof", "source", "refcode", "mofid", "is_experimental", "topology"])
    for r in csv.DictReader(fh):
        key = (r["source"], r["native_key"].strip())
        if key not in want or key in seen:
            continue
        seen.add(key)
        lab = TABLES[r["source"]][0]
        entry, exp = want[key]
        smiles = ".".join(x for x in (r["nodes"], r["linkers"]) if x)
        net = (r["topology"] or "").strip() or "UNKNOWN"
        cat = (r["cat"] or "").strip()
        cat = cat if cat.startswith("cat") or not cat else "cat" + cat
        mofid = (f"{smiles} MOFid-v1.{net}" + (f".{cat}" if cat else "")) if smiles else ""
        refcode = (r["refcode"] or "").strip().upper() if exp else ""
        n[(lab, "with a MOFid run")] += 1
        n[(lab, "experimental")] += exp
        if mofid:
            n[(lab, "with a MOFid string")] += 1
            n[(lab, "with a resolved net")] += not BAD.search(net)
        n[(lab, "run from: " + (r["run_from"] or "none"))] += 1
        rec = f"release/{lab}/{entry}"
        w1.writerow([rec, lab, refcode, "1" if exp else "0", net.split(",")[0], mofid, "", "", "", "", ""])
        w2.writerow([rec, lab, refcode, mofid, "TRUE" if exp else "FALSE", net.split(",")[0]])

cols = ["table rows", "with a MOFid run", "experimental", "with a MOFid string", "with a resolved net",
        "run from: own structure file", "run from: only run of its framework"]
L = [f"# MOFid strings from the release's MOFid runs: counts ({time.strftime('%d %b %Y %H:%M')})", "",
     f"From {a.tables.name}/ (rows of the tables) and {X.name}/mofid_entries.csv; written by release_ext/release_inputs.py. "
     "Counts only. 'only run of its framework' = the entry's own file has no run, and its framework has exactly one.", "",
     "| source | " + " | ".join(cols) + " |", "|---|" + "---:|" * len(cols)]
for lab, _, _ in TABLES.values():
    L.append(f"| {lab} | " + " | ".join(f"{n[(lab, c)]:,}" for c in cols) + " |")
L += ["", "CoRE MOF 2025: no MOFid runs in the release; its CSD-derived structures are counted through their CSD entries.", ""]
(X / "release_inputs_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print(f"done in {time.time() - t0:.0f} s: records_export.csv, fig2_identity.csv in {X}")
