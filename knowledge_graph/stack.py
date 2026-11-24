#!/usr/bin/env python3
"""Install, serve and test the PostgreSQL query interface and merged ontology."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
from database.client import Database, arguments
from database.reader_access import grants_sql
from ontology.serve import inline_units


def run(*args):
    subprocess.run([sys.executable, "-m", *map(str, args)], cwd=ROOT, check=True)


def connection_args(args):
    result = ["--psql", args.psql, "--dbname", args.dbname]
    for key in ("host", "port", "username"):
        if getattr(args, key):
            result += ["--" + key, str(getattr(args, key))]
    return result


def install_extension(args):
    folder = ROOT / "database/sql"
    # Atomic replacement: a failed extension build leaves the previous one intact.
    sql = (
        "BEGIN; SELECT pg_advisory_xact_lock(hashtext('local-stack-curated'));\n"
        + inline_units(
            (folder / "extensions.sql").read_text(),
            ROOT / "ontology/reference/units_om.csv",
        )
    )
    sql += "\n" + (folder / "synthesis.sql").read_text()
    sql += grants_sql() + "COMMIT;"
    Database(args).execute(sql)
    run("ontology.serve", "--merge-only")
    print("Ontology extension installed; existing reader credentials were preserved.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    install = commands.add_parser("install", help="Build derived query schemas.")
    arguments(install)
    install.add_argument("--replace", action="store_true")
    install.add_argument("--extension-only", action="store_true")
    serve = commands.add_parser("serve", help="Start Ontop with the merged ontology.")
    serve.add_argument("--ontop", required=True)
    serve.add_argument("--properties", required=True)
    serve.add_argument("--port", default="18080")
    test = commands.add_parser(
        "test", help="Verify coverage, queries and graph semantics."
    )
    arguments(test)
    test.add_argument("--endpoint", default="http://127.0.0.1:18080/sparql")
    test.add_argument("--output", type=Path, default=Path("results/current"))
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.command == "install":
        if not args.extension_only:
            extra = ["--replace"] if args.replace else []
            run("database.install", *connection_args(args), *extra)
        install_extension(args)
    elif args.command == "serve":
        run(
            "ontology.serve",
            "--ontop",
            args.ontop,
            "--properties",
            args.properties,
            "--port",
            args.port,
        )
    else:
        connection = connection_args(args)
        endpoint = ["--endpoint", args.endpoint]
        output = args.output.resolve()
        jobs = [
            ("tests.test_semantics", []),
            (
                "tests.test_release",
                connection + endpoint + ["--out", str(output / "release_checks.json")],
            ),
            (
                "tests.test_queries",
                connection + endpoint + ["--out", str(output / "benchmark")],
            ),
            (
                "tests.test_graph",
                connection + endpoint + ["--out", str(output / "graph_checks.json")],
            ),
            (
                "tests.test_details",
                connection + endpoint + ["--out", str(output / "details")],
            ),
            (
                "tests.test_extension",
                connection + endpoint + ["--out", str(output / "extension")],
            ),
            (
                "tests.test_examples",
                endpoint + ["--out", str(output / "examples")],
            ),
            (
                "tests.test_planned",
                connection + ["--out", str(output / "planned")],
            ),
        ]
        failed = []
        for script, options in jobs:
            try:
                run(script, *options)
            except subprocess.CalledProcessError:
                failed.append(script)
        if failed:
            raise SystemExit("Failed checks: " + ", ".join(failed))
        print("All release, benchmark, graph, detail and extension checks passed.")


if __name__ == "__main__":
    main()
