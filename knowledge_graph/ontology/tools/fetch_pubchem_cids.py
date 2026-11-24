#!/usr/bin/env python3
"""Refresh SynMOF reagent names, formulas and SMILES from PubChem CIDs.

Reads distinct compound IDs from mofs_qa.procedures using the PostgreSQL connection
settings and sends those IDs to PubChem. Writes ontology/reference/pubchem_cids.csv.
Run explicitly from knowledge_graph/: python3 -m ontology.tools.fetch_pubchem_cids.
"""

import csv
import io
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "reference/pubchem_cids.csv"
SQL = r"""SELECT DISTINCT split_part(trim(e.value), '.', 1)::int FROM mofs_qa.procedures p,
  jsonb_each_text(p.context_json::jsonb) e
WHERE p.source = 'synmof' AND e.key ~ '^(solvent|additive|other)[0-9]+$' AND trim(e.value) ~ '^[1-9][0-9]*(\.0+)?$'
ORDER BY 1"""


def main():
    cids = subprocess.run(
        ["psql", "-X", "-Atc", SQL], capture_output=True, text=True, check=True
    ).stdout.split()
    print(len(cids), "PubChem numbers in SynMOF")
    rows = {}
    for i in range(0, len(cids), 100):
        batch = ",".join(cids[i : i + 100])
        for props in (
            "Title,MolecularFormula,SMILES",
            "Title,MolecularFormula,IsomericSMILES",
        ):
            url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{batch}/property/{props}/CSV"
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "Mozilla/5.0 (research script)"}
                )
                text = urllib.request.urlopen(req, timeout=60).read().decode()
                break
            except Exception as e:  # older property name, or a passing error
                text, err = None, e
        if text is None:
            sys.exit(f"PubChem did not answer: {err}")
        for r in csv.DictReader(io.StringIO(text)):
            rows[int(r["CID"])] = (
                r.get("Title", ""),
                r.get("MolecularFormula", ""),
                r.get("SMILES") or r.get("IsomericSMILES", ""),
            )
        time.sleep(0.5)
    with OUT.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["cid", "title", "formula", "smiles"])
        for cid in sorted(rows):
            w.writerow([cid, *rows[cid]])
    print("wrote", OUT, "with", len(rows), "of", len(cids), "numbers named")


if __name__ == "__main__":
    main()
