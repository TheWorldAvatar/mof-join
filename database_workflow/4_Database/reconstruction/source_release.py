"""Reconstruct the complete Framework release from sources and saved analysis."""

import fcntl
import json
import os
import subprocess
import sys
import time

from support.postgres import Postgres
from support.project import BASE, digest

from reconstruction.release_package import DEFAULT_CACHE, sources, verify_cache

SCRIPTS = BASE / "3_Analysis_and_Linking/reconstruction"
STEPS = [
    ("source_staging", ["source_staging.py"]),
    ("assignments", ["assignments.py"]),
    ("source_rows", ["restore_parts.py", "source_rows"]),
    ("core_records", ["restore_entities.py", "core_records", "links", "entries"]),
    ("entry_counts", ["entry_counts.py"]),
    ("reported_records", ["restore_reported.py"]),
    ("core_addresses", ["core_source_map.py"]),
    ("analysis", ["restore_parts.py", "network", "fragments"]),
    ("direct_links", ["restore_direct.py"]),
    ("curves", ["restore_curves.py"]),
    ("procedures", ["restore_auxiliary.py", "procedures", "csd_models"]),
    ("identifiers", ["restore_auxiliary.py", "identifiers", "names"]),
    ("claims", ["restore_claims.py", "chemistry_bindings", "label_bindings"]),
    ("scalar_values", ["scalar_values.py"]),
    ("observations", ["restore_observations.py"]),
    ("archive_coordinates", ["restore_coordinates.py"]),
    ("api_coordinates", ["restore_coordinates.py", "--api"]),
    ("coordinate_metrics", ["coordinate_metrics.py"]),
    ("csd_metadata", ["restore_csd_metadata.py"]),
    ("pores", ["restore_pores.py"]),
    ("provenance", ["restore_metadata.py", "provenance"]),
    ("additional", ["restore_additional.py"]),
    ("overlays", ["restore_overlays.py"]),
    ("reference_claims", ["restore_reference_claims.py"]),
    ("reviews", ["restore_reviews.py"]),
    ("query_inputs", ["restore_query_inputs.py"]),
    ("metadata", ["restore_metadata.py", "manifests"]),
]


def plan(args=None):
    """Describe the route without connecting to PostgreSQL or reading large inputs."""
    return dict(
        mode="reconstruct",
        identity="Framework",
        datasets=13,
        cache=str(getattr(args, "decision_cache", None) or DEFAULT_CACHE),
        steps=[
            "Verify original sources and cache",
            "Extract original records",
            "Recover values; replay links and calculated results",
            "Finalize and check PostgreSQL",
        ],
        comparisons_repeated=False,
        reference_database_required=False,
        integrated_full_run_status="pending",
    )


def write(path, value):
    """Replace progress metadata atomically."""
    partial = path.with_suffix(".writing")
    partial.write_text(json.dumps(value, indent=2) + "\n")
    partial.replace(path)


def code_signature():
    """Prevent resuming a build after changing the reader or SQL implementation."""
    result = {}
    for stage in (
        "1_Extraction",
        "2_Interpretation",
        "3_Analysis_and_Linking",
        "4_Database",
    ):
        for path in sorted((BASE / stage).rglob("*")):
            if path.suffix in {".py", ".sql", ".yaml"} and "inputs" not in path.parts:
                result[str(path.relative_to(BASE))] = digest(path)
    return result


def run(args):
    """Load a new target; refuse overwrite, changed inputs or unsafe partial resume."""
    if args.datasets != "all" or args.reference_db:
        raise ValueError("Use all pinned sources; compare a reference separately")
    cache = (args.decision_cache or DEFAULT_CACHE).resolve()
    exports = (
        args.source_exports or BASE / "starting_datasets/csd/reconstruction_exports"
    ).resolve()
    manifest = verify_cache(cache)
    paths = sources(args.config, cache, exports)
    pg = Postgres(args)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with (output / "reconstruction.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return execute(args, pg, output, cache, exports, paths, manifest)


def execute(args, pg, output, cache, exports, paths, manifest):
    """Run bounded, sequential steps and retain their logs and completion markers."""
    status_path = output / "run.json"
    runtime_path = output / "reconstruction.json"
    runtime = dict(
        output=str(output),
        cache=str(cache),
        source_exports=str(exports),
        dbname=args.dbname,
        psql=pg.command,
        source_paths=paths,
        package_sha256=digest(cache / "package.json"),
        code=code_signature(),
    )
    if args.resume:
        if not status_path.exists() or json.loads(runtime_path.read_text()) != runtime:
            raise ValueError("Resume requires the same target, inputs and code")
        state = json.loads(status_path.read_text())
        if state.get("active_step"):
            raise ValueError(
                (
                    "A step was interrupted. Keep its logs; use a new empty "
                    "target/output. Partial tables are not replayed blindly."
                )
            )
        if state.get("status") == "complete":
            return state
    else:
        if status_path.exists() or runtime_path.exists():
            raise ValueError("Output already contains a reconstruction")
        occupied = pg.query(
            (
                "SELECT count(*) FROM pg_namespace WHERE nspname NOT IN "
                "('public','information_schema') AND nspname NOT LIKE "
                "'pg_%'"
            )
        )
        public = pg.query(
            (
                "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON "
                "n.oid=c.relnamespace WHERE n.nspname='public'"
            )
        )
        if int(occupied) or int(public):
            raise ValueError("Reconstruction target must be empty; nothing was deleted")
        state = dict(
            status="running",
            completed=[],
            active_step=None,
            started_at=time.time(),
            identity_model="Framework",
        )
        write(runtime_path, runtime)
        write(status_path, state)
    (output / "progress").mkdir(exist_ok=True)
    env = dict(
        os.environ,
        MOFS_RECONSTRUCTION_CONFIG=str(runtime_path),
        PYTHONDONTWRITEBYTECODE="1",
    )

    def step(name, action):
        if name in state["completed"]:
            return
        state["active_step"] = name
        write(status_path, state)
        action()
        state["completed"].append(name)
        state["active_step"] = None
        write(status_path, state)

    def command(name, command):
        with (output / (name + ".log")).open("w") as log:
            subprocess.run(
                command, env=env, stdout=log, stderr=subprocess.STDOUT, check=True
            )

    def extraction():
        target = output / "extraction"
        if args.reuse_extraction:
            source = args.reuse_extraction.resolve()
            expected = json.loads((cache / "network/datasets.json").read_text())
            for dataset, contract in expected.items():
                info = json.loads((source / dataset / "manifest.json").read_text())
                event = source / dataset / "records.jsonl.gz"
                if (
                    info["status"] != "complete"
                    or info.get("audit_only")
                    or (
                        info["artifacts"] != contract["artifacts"]
                        or digest(event) != info["event_file_sha256"]
                    )
                ):
                    raise ValueError(
                        "Changed or incomplete extracted source: " + dataset
                    )
            if target.exists():
                raise ValueError("Extraction output already exists")
            target.symlink_to(source, target_is_directory=True)
        else:
            command(
                "extraction",
                [
                    sys.executable,
                    str(BASE / "1_Extraction/extract.py"),
                    "run",
                    "--config",
                    str(args.config),
                    "--output",
                    str(target),
                    "--workers",
                    str(args.workers),
                ],
            )

    step("extraction", extraction)
    step(
        "schema",
        lambda: command(
            "schema",
            pg.command + ["-f", str(BASE / "4_Database/schema/framework_release.sql")],
        ),
    )
    for name, script in STEPS:
        arguments = [sys.executable, str(SCRIPTS / script[0]), *script[1:]]
        if script[0] == "restore_coordinates.py":
            arguments += ["--workers", str(args.workers)]
        step(name, lambda name=name, arguments=arguments: command(name, arguments))
    step(
        "finalize",
        lambda: command(
            "finalize",
            [
                sys.executable,
                str(BASE / "4_Database/reconstruction/finalize_source_release.py"),
            ],
        ),
    )
    state.update(
        status="complete",
        seconds=time.time() - state["started_at"],
        cache_sha256=digest(cache / "package.json"),
        qa_status="not_run",
        integrity_status="focused_checks_passed",
    )
    write(status_path, state)
    return state
