"""Replay the accepted release through four explicit checkpoint stages."""

import time

from support.postgres import Postgres
from support.project import BASE, module, write_json

from reconstruction.restore import assert_empty


def plan():
    """Describe the default release output and the limits of checkpoint replay."""
    return {
        "mode": "curated_release_replay",
        "release": "20261103-relationships-v1",
        "stages": {
            "1_Extraction": "Verify saved source rows, coordinates and evidence",
            "2_Interpretation": "Bind saved observations to accepted semantic rules",
            "3_Analysis_and_Linking": "Check saved decisions; preserve numerical IDs",
            "4_Database": "Load the curated relational schema and validate the release",
        },
        "output": "Previous curated PostgreSQL schemas; no research candidate network",
        "reuses": "Saved normalized data, accepted links, coordinates and material IDs",
        "fresh_scientific_recomputation": False,
        "boundary": (
            "All pinned datasets are reconstructed together. Changed sources and "
            "subsets need new scientific validation; they cannot replay this release."
        ),
    }


def run(args):
    """Build only into a new target and mark completion only after validation."""
    if args.output.exists():
        raise ValueError("Choose a new run directory")
    pg = Postgres(args)
    assert_empty(pg)
    if pg.query("SELECT to_regnamespace('mofs_network') IS NOT NULL") != "f":
        raise ValueError("Research network present; choose an empty database")
    args.output.mkdir(parents=True)
    status = dict(status="running", plan=plan(), steps={}, target_database=args.dbname)
    started = time.monotonic()
    write_json(args.output / "run.json", status)
    try:
        extraction = module(
            "release_inputs", BASE / "4_Database/reconstruction/inputs.py"
        )
        interpretation = module(
            "release_semantics", BASE / "4_Database/reconstruction/release_semantics.py"
        )
        analysis = module(
            "curated_release", BASE / "4_Database/reconstruction/curated_release.py"
        )
        database = module(
            "curated_loader", BASE / "4_Database/reconstruction/loader.py"
        )
        inputs = extraction.prepare(args.output / "1_Extraction")
        status["steps"]["extraction"] = {"verified_artifacts": len(inputs["artifacts"])}
        semantics = interpretation.prepare(inputs, args.output / "2_Interpretation")
        status["steps"]["interpretation"] = semantics
        bundle = analysis.prepare(
            inputs, semantics, args.output / "3_Analysis_and_Linking"
        )
        status["steps"]["analysis"] = bundle["evidence"]
        write_json(args.output / "run.json", status)
        status["steps"]["database"] = database.run(
            pg,
            args.output / "3_Analysis_and_Linking/curated_bundle.json",
            args.output / "4_Database",
        )
        status.update(status="complete", elapsed_seconds=time.monotonic() - started)
        write_json(args.output / "run.json", status)
        return status
    except BaseException as error:
        status.update(
            status="failed",
            error=str(error),
            elapsed_seconds=time.monotonic() - started,
        )
        write_json(args.output / "run.json", status)
        raise
