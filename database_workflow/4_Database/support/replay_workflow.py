"""Replay all stage handoffs using explicitly saved scientific calculations."""

import json
import subprocess
import sys
import time

from interpretation.bundles import digest, save
from interpretation.replay import prepare as interpret
from linking.replay import prepare as link
from linking.replay import reference_names
from loaders.replay import run as load_database
from reconstruction.release_evidence import audit
from reconstruction.replay_contract import RULES
from reconstruction.reviewed import load_arc_corrections
from reconstruction.sources import verified_sources

from support.postgres import Postgres
from support.project import BASE, artifacts, check_inputs


def plan():
    """State replay inputs and the distinction from fresh scientific reconstruction."""
    return dict(
        mode="replay",
        stages=[
            "1_Extraction",
            "2_Interpretation",
            "3_Analysis_and_Linking",
            "4_Database",
        ],
        calculations="none; missing saved evidence is an error",
        reused=(
            "accepted base structures, numerical IDs, "
            "normalized properties and evidence"
        ),
        regenerated=(
            "extracted/typed source records, qualified links and PostgreSQL views"
        ),
        target="Mofs_db_test; equality is tested, not assumed",
    )


def prepare(args):
    """Prepare the four-stage test inputs without invoking any structural tools."""
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    if (output / "3_Analysis_and_Linking").exists():
        raise ValueError(
            "Use a new run directory; an existing network is not overwritten"
        )
    check_inputs()
    frozen = dict(
        artifacts=artifacts(),
        rules={p: digest(BASE / p) for p in RULES},
        relationship_audit=audit(),
    )
    extraction = args.reuse_extraction or output / "1_Extraction"
    if args.reuse_extraction is None:
        subprocess.run(
            [
                sys.executable,
                str(BASE / "1_Extraction/extract.py"),
                "run",
                "--config",
                str(BASE / "1_Extraction/datasets.yaml"),
                "--output",
                str(extraction),
                "--workers",
                str(args.workers),
            ],
            check=True,
        )
    sources = verified_sources(extraction)
    # Verify original bytes even when the extraction is reused.
    for _, source in sources:
        for artifact in source["artifacts"]:
            if digest(BASE / artifact["file"]) != artifact["sha256"]:
                raise ValueError("Changed provider file: " + artifact["file"])
    if args.reuse_extraction:
        save(
            output / "1_Extraction/reuse.json",
            dict(
                directory=str(extraction.resolve()),
                sources={m["dataset"]: m["event_file_sha256"] for _, m in sources},
                verified=True,
            ),
        )
    decisions = json.loads((BASE / RULES[3]).read_text())
    interpretation = output / "2_Interpretation"
    started = time.monotonic()
    interpreted = interpret(
        sources,
        interpretation,
        decisions,
        BASE / "starting_datasets",
        limit=getattr(args, "rehearsal_limit", 0),
    )
    stage2_seconds = time.monotonic() - started
    evidence = BASE / "4_Database/inputs/evidence"
    started = time.monotonic()
    network = link(
        interpretation,
        output / "3_Analysis_and_Linking",
        frozen,
        reference_names(evidence / "identifiers.jsonl.gz", evidence / "names.jsonl.gz"),
        load_arc_corrections(),
    )
    save(
        output / "preparation.json",
        dict(
            status="complete",
            plan=plan(),
            rehearsal=interpreted["rehearsal"],
            interpretation_seconds=stage2_seconds,
            linking_seconds=time.monotonic() - started,
            network=network,
        ),
    )
    return output / "3_Analysis_and_Linking"


def run(args):
    """Build a new release and optionally compare it with an untouched reference."""
    if args.output.exists():
        raise ValueError("Use a new run directory")
    pg = Postgres(args)
    from reconstruction.restore import assert_empty

    assert_empty(pg)
    if (
        pg.query(
            "SELECT to_regnamespace('mofs_reported') IS NULL "
            "AND to_regnamespace('mofs_network') IS NULL"
        )
        != "t"
    ):
        raise ValueError("Target must be empty")
    network = prepare(args)
    result = load_database(pg, network, args.output / "4_Database")
    reference_name = getattr(args, "reference_db", None)
    if reference_name:
        import copy

        from validation.compare_snapshot import compare

        options = copy.copy(args)
        options.dbname = reference_name
        result["comparison"] = compare(
            pg,
            Postgres(options),
            args.output / "comparison.json",
            workers=2,
            revised=True,
        )
    save(args.output / "run.json", result)
    return result


def rehearse(args):
    """Run a bounded real-source comparison on an isolated PostgreSQL server."""
    if args.output.exists():
        raise ValueError("Use a new rehearsal output directory")
    prepare(args)
    subprocess.run(
        [
            sys.executable,
            str(BASE / "4_Database/tests/check_replay_postgres.py"),
            "--output",
            str(args.output),
            "--host",
            args.host,
            "--port",
            str(args.port or 55607),
            "--psql",
            args.psql,
        ],
        check=True,
    )
    return json.loads((args.output / "rehearsal.json").read_text())
