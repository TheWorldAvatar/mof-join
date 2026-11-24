#!/usr/bin/env python3
"""Recreate the frozen MOF release in PostgreSQL from local, verified inputs."""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from support.connection import connection_options
from support.project import BASE, artifacts, check_inputs, load, write_json


def plan(selection="all", mode="restore"):
    keys = {
        x["key"]
        for x in load(BASE / "4_Database/reconstruction/reference/datasets.json")[
            "source_families"
        ]
    }
    selected = (
        keys if selection in ("all", "release:20261021") else set(selection.split(","))
    )
    if selected - keys:
        raise ValueError("Unregistered datasets: " + ", ".join(sorted(selected - keys)))
    if mode != "restore" or selected != keys:
        raise ValueError(
            (
                "This version reconstructs the exact full release. Source-subset "
                "assembly and raw-data recomputation are not implemented; no "
                "calculation or database write was started."
            )
        )
    return {
        "release": "20261021",
        "mode": "restore",
        "revision": "20261103-relationships-v1",
        "datasets": sorted(keys),
        "inputs": [
            {"path": x["path"], "sha256": x["sha256"], "bytes": x["bytes"]}
            for x in artifacts()
        ],
        "output": (
            "PostgreSQL schemas mofs, mofs_source_data, mofs_registry, mofs_clean, "
            "mofs_recovered, mofs_context, mofs_quality and mofs_links"
        ),
        "scope": (
            "Restore frozen accepted data/links and persistent IDs. Does not rerun "
            "parsing, candidate discovery, grouping or scientific acceptance."
        ),
        "steps": [
            "Verify local input hashes",
            "Refuse existing target schemas",
            "Load release SQL",
            "Restore repaired source inputs",
            "Import persistent ID registry",
            "Apply observation acceptance/context rules",
            "Restore recovered properties and fragments",
            "Restore linked ARC auxiliary rows",
            "Resolve verified CoRE/ARC source definitions and surface-area conventions",
            "Install typed source relationships and their evidence",
            "Validate counts, relationships and reference queries",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="command", required=True)
    cmds.add_parser(
        "datasets", help="List the 13 recorded source families and versions"
    )
    cmds.add_parser(
        "check", help="Verify the size and SHA-256 of every local data artifact"
    )
    p = cmds.add_parser(
        "plan", help="Describe the supported reconstruction; does not start PostgreSQL"
    )
    p.add_argument("--datasets", default="all")
    p.add_argument(
        "--mode", choices=["restore", "assemble", "recompute"], default="restore"
    )
    p.add_argument("--output", type=Path)
    for action in ["restore", "validate"]:
        sub = cmds.add_parser(
            action,
            help="Load the frozen release and registry"
            if action == "restore"
            else "Check the restored PostgreSQL data",
        )
        connection_options(sub)
        if action == "validate":
            sub.add_argument(
                "--database-only",
                action="store_true",
                help=(
                    "Validate a standalone dump without the five frozen query fixtures"
                ),
            )
    p = cmds.add_parser("query", help="Inspect a material ID or full CSD refcode")
    connection_options(p)
    p.add_argument("identifier")
    p = cmds.add_parser(
        "compare",
        help="Diagnose explicit structure pairs without changing material IDs",
    )
    connection_options(p)
    p.add_argument("--pairs", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--timeout", type=int, default=30)
    args = parser.parse_args(argv)
    try:
        if args.command == "datasets":
            result = [
                {
                    k: x[k]
                    for k in [
                        "key",
                        "provider_record",
                        "provider_version",
                        "retained_entries",
                        "accepted_entries",
                    ]
                }
                for x in load(
                    BASE / "4_Database/reconstruction/reference/datasets.json"
                )["source_families"]
            ]
        elif args.command == "check":
            result = check_inputs()
        elif args.command == "plan":
            result = plan(args.datasets, args.mode)
            if args.output:
                write_json(args.output, result)
        else:
            from support.postgres import Postgres
            from validation.base import validate

            from reconstruction.restore import restore

            pg = Postgres(args)
            if args.command == "restore":
                result = restore(pg, args.reports)
            elif args.command == "validate":
                result = validate(pg, args.reports, args.database_only)
            elif args.command == "compare":
                sys.path[:0] = [str(BASE), str(BASE / "3_Analysis_and_Linking")]
                from support.compare_pairs import compare_pairs

                result = compare_pairs(args.pairs, pg, args.output, args.timeout)
            else:
                token = args.identifier.upper().removeprefix("CSD:")
                if token.isdecimal():
                    where = "m.mof_id=" + str(int(token))
                elif re.fullmatch(r"[A-Z]{6}[0-9]{0,2}", token):
                    where = (
                        (
                            "m.mof_id IN (SELECT mof_id FROM mofs.identifiers WHERE "
                            "key='CSD:"
                        )
                        + token
                        + "')"
                    )
                else:
                    raise ValueError(
                        "Use a numerical material ID or a full CSD refcode"
                    )
                result = pg.rows(
                    "SELECT m.* FROM mofs.mofs m WHERE " + where + " ORDER BY m.mof_id"
                )
                for row in result:
                    mid = str(row["mof_id"])
                    row["accepted_sources"] = pg.rows(
                        (
                            "SELECT e.source,count(*) entries FROM "
                            "mofs.accepted_entries a JOIN mofs.entries e "
                            "USING(entity_id) WHERE a.mof_id="
                        )
                        + mid
                        + " GROUP BY e.source ORDER BY e.source"
                    )
                    row["property_coverage"] = pg.rows(
                        (
                            "SELECT property,unit,count(*) observations FROM "
                            "mofs_context.all_observations WHERE mof_id="
                        )
                        + mid
                        + " GROUP BY property,unit ORDER BY property,unit"
                    )
                    row["fragment_coverage"] = pg.rows(
                        (
                            "SELECT role,origin,count(*) assertions FROM "
                            "mofs_recovered.node_linker_assertions WHERE mof_id="
                        )
                        + mid
                        + " GROUP BY role,origin ORDER BY role,origin"
                    )
                    row["additional_relationships"] = pg.rows(
                        (
                            "SELECT * FROM mofs_links.material_relationships WHERE "
                            "left_mof_id="
                        )
                        + mid
                        + " OR right_mof_id="
                        + mid
                        + " ORDER BY left_mof_id,right_mof_id,relation"
                    )
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except Exception as error:
        print("Error: " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
