"""Run the 21 benchmark questions on the joined database (SQL route; Ontop not needed).

Uses the reviewed queries and ask.answer() of the knowledge_graph code, in either layout:
  release 20261029: curated/ (unpacked in marcello_release/curated_20261029); needs `python3 curated/install.py`
  Framework release: knowledge_graph/ of OntoMOFs_vkg branch integrated-mof-workflow;
                              needs `python3 stack.py install`. Point MOFS_CURATED at that knowledge_graph folder.

Writes
  results/release_questions/full/Gxx.json   full answers; they may hold CSD values, so they stay on this machine
  results/release_questions/summary.md      safe to share: rows from the csd and core2025 sources are counted,
                                             not shown; G10 and G18 show only their statistics
Run, release 20261029:
    cd paper
    PGPORT=5433 PGDATABASE=mofs_shared python3 checks/release_questions.py
Framework release:
    cd paper
    MOFS_CURATED=../knowledge_graph PGPORT=5433 PGDATABASE=mofs_frameworks \
      python3 checks/release_questions.py --label "Framework release 20261117-framework-v1" --out results/release_questions_20261118
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
# the query code; MOFS_CURATED points at another version (release_ext/intake/intake_release.sh sets it)
CURATED = Path(os.environ.get("MOFS_CURATED", REPO / "marcello_release" / "curated_20261029" / "local-stack" / "curated"))
sys.path.insert(0, str(CURATED))
if (CURATED / "database" / "client.py").exists():   # Framework release: knowledge_graph/ layout
    from database.client import Database, arguments  # noqa: E402
    from questions import ask  # noqa: E402
else:                                                # release 20261029: curated/ layout
    from db import Database, arguments  # noqa: E402
    import ask  # noqa: E402

LICENSED = ("csd", "core2025")      # rows from these sources (or sources named after them) are counted, never shown
ONLY_ANALYSIS = {"G10", "G18"}      # per-structure rows; show the statistics only
MAX_ROWS = 30

p = argparse.ArgumentParser(description=__doc__)
arguments(p)
p.add_argument("--only", help="comma-separated question ids, e.g. G01,G02")
p.add_argument("--out", type=Path, default=REPO / "results" / "release_questions",
               help="output folder (default results/release_questions); another folder keeps a run on another database apart")
p.add_argument("--label", default="release 20261029", help="release name for the summary title")
a = p.parse_args()
db = Database(a)
ids = a.only.split(",") if a.only else [f"G{i:02d}" for i in range(1, 22)]
OUT = a.out.resolve()
(OUT / "full").mkdir(parents=True, exist_ok=True)


def split(rows):
    shown, hidden = [], 0
    for r in rows:
        if isinstance(r, dict) and any("source" in str(k).lower() and str(v).lower().startswith(LICENSED)
                                       for k, v in r.items()):
            hidden += 1
        else:
            shown.append(r)
    return shown, hidden


def fmt(v):
    if isinstance(v, float):
        return f"{v:.4g}"
    return "" if v is None else str(v).replace("|", "/").replace("\n", " ")


def table(rows):
    if not rows:
        return ["(no rows)"]
    cols = []
    for r in rows:
        for k in (r if isinstance(r, dict) else {"value": r}):
            if k not in cols:
                cols.append(k)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows[:MAX_ROWS]:
        r = r if isinstance(r, dict) else {"value": r}
        lines.append("| " + " | ".join(fmt(r.get(c)) for c in cols) + " |")
    if len(rows) > MAX_ROWS:
        lines.append(f"({len(rows) - MAX_ROWS} more rows in the full answer)")
    return lines


summary, md = [], []
for qid in ids:
    t = time.monotonic()
    try:
        res = ask.answer(qid, database=db)
        err = None
    except Exception as e:  # keep going; one failing question must not stop the others
        res, err = None, str(e).strip().splitlines()[-1][:300] if str(e).strip() else repr(e)
    secs = time.monotonic() - t
    if err:
        summary.append(f"| {qid} | FAILED | {secs:.1f} | | |")
        md += [f"## {qid}", "", f"FAILED after {secs:.1f} s: {err}", ""]
        print(f"{qid} FAILED ({secs:.1f} s)")
        continue
    (OUT / "full" / f"{qid}.json").write_text(json.dumps(res, indent=2, default=str))
    rows = res.get("rows", [])
    shown, hidden = split(rows)
    summary.append(f"| {qid} | ok | {secs:.1f} | {len(rows)} | {hidden} |")
    md += [f"## {qid} {res.get('title', '')}", "",
           f"Status: {res.get('answer_status', '')}. Limitation: {res.get('limitation_reason', '')}", "",
           f"Ran in {secs:.1f} s; {len(rows)} rows, {hidden} of them from csd/core2025 (counted, not shown).", ""]
    if qid in ONLY_ANALYSIS:
        md += ["(rows not shown: one per structure)", ""]
    else:
        md += table(shown) + [""]
    if "analysis" in res:
        md += ["Analysis:", "", "```", json.dumps(res["analysis"], indent=1, default=str), "```", ""]
    for name, drows in (res.get("details") or {}).items():
        dshown, dhidden = split(drows)
        md += [f"Detail '{name}': {len(drows)} rows, {dhidden} from csd/core2025 (counted, not shown)", ""]
        md += table(dshown) + [""]
    print(f"{qid} ok ({secs:.1f} s, {len(rows)} rows)")

head = [f"# Benchmark questions on {a.label} (SQL route, database {a.dbname})", "",
        "Rows from the csd and core2025 sources are counted, not shown (CCDC licence). Full answers: " + (str(OUT.relative_to(REPO)) if OUT.is_relative_to(REPO) else str(OUT)) + "/full/ (stay on this PC).", "",
        "| question | ran | seconds | rows | rows from csd/core2025 |", "|---|---|---|---|---|"] + summary + [""]
(OUT / "summary.md").write_text("\n".join(head + md) + "\n")
print(f"wrote {OUT / 'summary.md'}")
