#!/usr/bin/env python3
"""Answer a reviewed competency question via SQL or SPARQL, with scope and limitations."""

import argparse
import csv
import json
from pathlib import Path

from database.client import Database, arguments
from questions.client import sparql, spearman
from questions.details import DETAILS, comparison_analysis

B = Path(__file__).resolve().parent / "competency"


def answer(question_id, endpoint="http://127.0.0.1:18080/sparql", database=None):
    """Small integration function for Marie: no free-form SQL or invented query semantics."""
    contracts = {
        r["id"]: r for r in csv.DictReader((B / "contracts.tsv").open(), delimiter="\t")
    }
    if question_id not in contracts:
        raise ValueError("Unknown competency question; use G01 to G21.")
    extension = "sql" if database else "rq"
    query = (B / "queries" / f"{question_id}.{extension}").read_text()
    rows = database.rows(query) if database else sparql(endpoint, query)
    result = dict(
        contracts[question_id], route="sql" if database else "sparql", rows=rows
    )
    if question_id == "G18":
        result["analysis"] = spearman(rows)
    if question_id == "G10":
        result["analysis"] = comparison_analysis(rows)
    if question_id in DETAILS:
        result["details"] = {
            name: database.rows(sql) if database else sparql(endpoint, rq)
            for name, sql, rq in DETAILS[question_id]
        }
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("question_id")
    p.add_argument("--route", choices=["sql", "sparql"], default="sparql")
    p.add_argument("--endpoint", default="http://127.0.0.1:18080/sparql")
    arguments(p)
    a = p.parse_args()
    print(
        json.dumps(
            answer(
                a.question_id, a.endpoint, Database(a) if a.route == "sql" else None
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
