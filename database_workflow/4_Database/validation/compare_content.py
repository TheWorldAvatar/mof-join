"""Compare scientific content inventories without assuming matching table schemas."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE), str(BASE / "4_Database")]
from support.postgres import Postgres
from support.project import write_json


def queries(kind):
    """Keep the old-schema adapter optional and outside fresh assembly."""
    if kind == "curated":
        from validation.content_inventory import QUERIES

        return QUERIES
    return {
        "records": """SELECT jsonb_build_array(dataset,
            payload->'source'->>'content_sha256') FROM mofs_network.entities
            WHERE kind='record'""",
        "structures": """SELECT jsonb_build_array(source_sha256)
            FROM mofs.representations""",
        "properties": """SELECT jsonb_build_array(e.source,
            e.source_information->'source'->>'content_sha256',o.property,
            o.field,o.value,o.unit,o.method,o.context_json)
            FROM mofs.accepted_observations o JOIN mofs.entries e USING(entity_id)""",
    }


def export(pg, sql, path):
    """Export under a read-only transaction and sort without materializing in RAM."""
    env = dict(pg.env, PGOPTIONS="-c default_transaction_read_only=on", LC_ALL="C")
    raw = path.with_suffix(".raw")
    with raw.open("wb") as stream:
        subprocess.run(
            pg.command + ["-Atq", "-c", sql], env=env, stdout=stream, check=True
        )
    subprocess.run(
        ["sort", "-S", "256M", "-T", str(path.parent), "-o", str(path), str(raw)],
        env=env,
        check=True,
    )
    raw.unlink()


def difference(left, right):
    """Count multiset differences, retaining a small set of diagnostic examples."""
    missing = additional = common = 0
    examples = {"missing": [], "additional": []}
    with left.open() as a, right.open() as b:
        x, y = a.readline(), b.readline()
        while x or y:
            if x and y and x == y:
                common += 1
                x, y = a.readline(), b.readline()
            elif x and (not y or x < y):
                missing += 1
                if len(examples["missing"]) < 10:
                    examples["missing"].append(json.loads(x))
                x = a.readline()
            else:
                additional += 1
                if len(examples["additional"]) < 10:
                    examples["additional"].append(json.loads(y))
                y = b.readline()
    return dict(
        common=common, missing=missing, additional=additional, examples=examples
    )


def main():
    """Compare two stable databases; never modify either or infer scientific parity."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-db", required=True)
    parser.add_argument(
        "--reference-kind", choices=["network", "curated"], default="network"
    )
    parser.add_argument("--dbname", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--host")
    parser.add_argument("--port")
    parser.add_argument("--username")
    parser.add_argument("--psql", default="psql")
    args = parser.parse_args()
    args.service = None
    if args.dbname == args.reference_db or args.output.exists():
        parser.error("Use distinct databases and a new output file")
    current = Postgres(args)
    args.dbname = args.reference_db
    reference = Postgres(args)
    result = dict(
        scope="Content multiset comparison; not a proof of identity correctness",
        details={},
    )
    with tempfile.TemporaryDirectory(prefix="mof-content-") as temporary:
        for name, query in queries("network").items():
            a, b = Path(temporary) / (name + ".old"), Path(temporary) / (name + ".new")
            export(reference, queries(args.reference_kind)[name], a)
            export(current, query, b)
            result["details"][name] = difference(a, b)
    result["exact_inventory_match"] = all(
        r["missing"] == r["additional"] == 0 for r in result["details"].values()
    )
    write_json(args.output, result)
    print(json.dumps(result, indent=2))
    return 0 if result["exact_inventory_match"] else 1


if __name__ == "__main__":
    sys.exit(main())
