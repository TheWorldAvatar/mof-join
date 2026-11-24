"""Build a release retaining reported data independently of accepted links."""

import copy
import json
import subprocess
import sys
import time

from support.postgres import Postgres
from support.project import BASE, digest, module, write_json
from validation.base import validate

from reconstruction.saved_identity import finalize, is_framework_database


def plan():
    """Describe source retention and the boundary around accepted identities."""
    return {
        "mode": "revised",
        "release": "20261117-framework-v1",
        "stages": [
            "verify extraction",
            "interpret reported subjects",
            "qualify links independently",
            "publish PostgreSQL views",
        ],
        "base": "accepted release; reviewed identity corrections applied",
        "retention": "all extracted rows, including unlinked and flagged records",
        "identity": "accepted structures plus eight reviewed ARC corrections",
        "geometry_recomputed": False,
    }


def run(args):
    """Extend a validated accepted-release copy, never an arbitrary database."""
    pg = Postgres(args)
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    status_path = output / "run.json"
    if status_path.exists() and not args.resume:
        raise ValueError("Use a new output directory or explicitly --resume")
    status = (
        json.loads(status_path.read_text())
        if status_path.exists()
        else {
            "status": "running",
            "plan": plan(),
            "database": args.dbname,
            "sources": {},
        }
    )
    if status["database"] != args.dbname:
        raise ValueError("Resume database mismatch")
    started = time.monotonic()
    try:
        if is_framework_database(pg):
            if not args.resume:
                raise ValueError("Target is already a Framework release")
            from validation.commands import validate as validate_completed

            result = validate_completed(pg, output / "validation", database_only=True)
            status.update(status="complete", validation=result)
            write_json(status_path, status)
            return status
        if not args.base_ready and not status.get("base_validated"):
            from reconstruction.curated_pipeline import run as restore_base

            base_args = copy.copy(args)
            base_args.output = output / "accepted_base"
            restore_base(base_args)
        if args.reuse_extraction is None:
            args.reuse_extraction = output / "source_extraction"
            if not args.reuse_extraction.exists():
                subprocess.run(
                    [
                        sys.executable,
                        str(BASE / "1_Extraction/extract.py"),
                        "run",
                        "--config",
                        str(BASE / "1_Extraction/datasets.yaml"),
                        "--output",
                        str(args.reuse_extraction),
                        "--workers",
                        str(args.workers),
                    ],
                    check=True,
                )
        extract = module(
            "retained_sources", BASE / "4_Database/reconstruction/sources.py"
        )
        loader = module("retained_loader", BASE / "4_Database/loaders/reported.py")
        linking = module(
            "retained_linking", BASE / "4_Database/loaders/reference_links.py"
        )
        sources = extract.verified_sources(args.reuse_extraction)
        # CIF bytes are the only inputs read outside the verified event stream.
        for _, info in sources:
            if info["dataset"] == "csd":
                for artifact in info["artifacts"]:
                    if (
                        artifact["file"].endswith(".zip")
                        and digest(BASE / artifact["file"]) != artifact["sha256"]
                    ):
                        raise ValueError("Changed CSD archive: " + artifact["file"])
        write_json(
            output / "1_Extraction/manifests.json",
            {info["dataset"]: info for _, info in sources},
        )
        if "base_validated" not in status:
            validate(pg, output / "base_validation", database_only=True)
            status["base_validated"] = True
            write_json(status_path, status)
        if pg.query("SELECT to_regnamespace('mofs_reported') IS NULL") == "t":
            pg.query((BASE / "4_Database/schema/retained_schema.sql").read_text())
            pg.query(
                "CREATE INDEX IF NOT EXISTS records_source_position "
                "ON mofs.records(table_id,ordinal)"
            )
            pg.query(
                "CREATE INDEX IF NOT EXISTS source_tables_source_locator "
                "ON mofs.source_tables(source,locator)"
            )
        decisions_path = (
            BASE / "3_Analysis_and_Linking/reviewed_evidence/records/synmof.json"
        )
        decisions = json.loads(decisions_path.read_text())
        write_json(
            output / "2_Interpretation/rules.json",
            {
                "decisions_sha256": digest(decisions_path),
                "interpretation_code_sha256": {
                    str(path.relative_to(BASE)): digest(path)
                    for path in (BASE / "2_Interpretation/interpretation").rglob("*.py")
                },
                "linker_sha256": digest(BASE / "4_Database/loaders/reference_links.py"),
                "reference_rules_sha256": digest(
                    BASE / "3_Analysis_and_Linking/linking/reference_links.py"
                ),
                "retention_requires_link": False,
            },
        )
        order = ["park", "nist", "synmof", "csd", "bio"]
        sources.sort(
            key=lambda item: order.index(item[1]["dataset"])
            if item[1]["dataset"] in order
            else 20
        )
        loaded = {
            r["dataset"]: r["manifest"]["event_file_sha256"]
            for r in pg.rows("SELECT dataset,manifest FROM mofs_reported.sources")
        }
        for path, info in sources:
            source = info["dataset"]
            if source in loaded:
                if loaded[source] != info["event_file_sha256"]:
                    raise ValueError("Resume extraction differs: " + source)
                continue
            print("Retaining source: " + source, flush=True)
            status["sources"][source] = loader.load_source(
                pg,
                path,
                info,
                output / "4_Database",
                decisions,
            )
            write_json(status_path, status)
        if not status.get("csd_models_loaded"):
            pg.query("TRUNCATE mofs_reported.csd_models")
            loader.load_csd_models(
                pg, BASE / "starting_datasets", output / "4_Database"
            )
            status["csd_models_loaded"] = True
            write_json(status_path, status)
        loader.refresh_park(pg, output / "4_Database")
        linking.run(pg, output / "3_Analysis_and_Linking")
        pg.query((BASE / "4_Database/schema/retained_views.sql").read_text())
        metadata = {
            "release": "20261116-retained-records-v1",
            "retention_requires_structure": False,
            "code_sha256": {
                p: digest(BASE / p)
                for p in (
                    "4_Database/reconstruction/revised_pipeline.py",
                    "4_Database/reconstruction/saved_identity.py",
                    "4_Database/reconstruction/sources.py",
                    "2_Interpretation/interpretation/normalization.py",
                    "2_Interpretation/interpretation/datasets/park/rules.py",
                    "4_Database/loaders/reference_links.py",
                    "4_Database/reconstruction/reviewed.py",
                    "4_Database/reconstruction/decisions/arc_frameworks.json",
                    "3_Analysis_and_Linking/reviewed_evidence/records/arc_frameworks.json",
                    "3_Analysis_and_Linking/linking/reference_links.py",
                    "4_Database/loaders/reported.py",
                    "4_Database/schema/retained_schema.sql",
                    "4_Database/schema/retained_views.sql",
                )
            },
        }
        encoded = json.dumps(metadata).replace("'", "''")
        pg.query(
            "INSERT INTO mofs_release.build_info VALUES "
            f"('release_metadata','{encoded}'::jsonb) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value"
        )
        from validation.release import validate as validate_revised

        status["framework_projection"] = finalize(pg, output / "framework_projection")
        result = validate_revised(pg)
        write_json(output / "validation.json", result)
        if not all(result["checks"].values()):
            raise ValueError("Revised-release validation failed")
        status.update(
            status="complete",
            elapsed_seconds=time.monotonic() - started,
            validation=result,
        )
        write_json(status_path, status)
        return status
    except BaseException as error:
        status.update(status="failed", error=str(error))
        write_json(status_path, status)
        raise
