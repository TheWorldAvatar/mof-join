"""Run the validation appropriate to a saved-base or revised database."""

import argparse
import json
import sys

from reconstruction.saved_identity import is_framework_database
from support.connection import connection_options
from support.postgres import Postgres
from support.project import write_json

from validation.base import validate as validate_base
from validation.frameworks import validate as validate_frameworks
from validation.release import validate as validate_release


def validate(pg, reports, kind="auto", database_only=False):
    """Require complete revised schemas and validate both the base and added data."""
    if (
        pg.query("SELECT to_regclass('mofs_release.reconstruction_info') IS NOT NULL")
        == "t"
    ):
        if kind not in {"auto", "revised"}:
            raise ValueError("Source reconstruction is a revised Framework release")
        from validation.source_release import validate as validate_source_release

        result = validate_source_release(pg)
        reports.mkdir(parents=True, exist_ok=True)
        write_json(reports / "release_validation.json", result)
        return result
    present = set(
        pg.query(
            "SELECT nspname FROM pg_namespace "
            "WHERE nspname IN ('mofs_reported','mofs_release','mofs_network')"
        ).splitlines()
    )
    if "mofs_network" in present:
        raise ValueError("A research network is not a saved-release database")
    if present and present != {"mofs_reported", "mofs_release"}:
        raise ValueError("Incomplete revised-release schema inventory")
    actual = "revised" if present else "curated"
    if kind not in {"auto", actual}:
        raise ValueError(f"Requested {kind} validation, but database is {actual}")
    reports.mkdir(parents=True, exist_ok=True)
    canonical = is_framework_database(pg)
    result = {
        "kind": actual,
        "identity_model": "Framework" if canonical else "legacy Material",
        "base": validate_frameworks(pg)
        if canonical
        else validate_base(pg, reports, database_only=database_only),
    }
    if actual == "revised":
        result["revised"] = validate_release(pg)
        write_json(reports / "release_validation.json", result["revised"])
        if not all(result["revised"]["checks"].values()):
            raise RuntimeError(
                "Revised release validation failed; inspect " + str(reports)
            )
    result["passed"] = True
    return result


def main(argv=None):
    """Validate an existing release without loading or modifying its records."""
    parser = argparse.ArgumentParser(description=__doc__)
    connection_options(parser)
    parser.add_argument(
        "--kind", choices=["auto", "curated", "revised"], default="auto"
    )
    parser.add_argument("--database-only", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = validate(Postgres(args), args.reports, args.kind, args.database_only)
        print(json.dumps(result, indent=2))
        return 0
    except Exception as error:
        print("Error: " + str(error), file=sys.stderr)
        return 1
