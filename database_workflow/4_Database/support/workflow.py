"""Run experimental source analysis; its evidence graph is not a curated release."""

import copy
import importlib.util
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(BASE / p)
    for p in (
        "1_Extraction",
        "2_Interpretation",
        "3_Analysis_and_Linking",
        "4_Database",
    )
]
from adapters.adapters import resolve as resolve_extractor
from adapters.config import inside, verify_file
from adapters.config import load as load_datasets
from interpretation.runner import run as interpret
from reconstruction.restore import assert_empty

from support.postgres import Postgres
from support.project import load, write_json


def interpretation_mapping(dataset):
    """Resolve an optional source field definition relative to the dataset root."""
    mapping = dataset.get("interpretation", {}).get("mapping")
    return inside(dataset["root"], mapping) if mapping else None


def module(name, path):
    """Load a stage entry point using its absolute path."""
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    sys.modules[name] = result
    spec.loader.exec_module(result)
    return result


def verify_configuration(datasets, manifests):
    """Reject changed YAML versions, readers, options or source bytes before reuse."""
    for dataset in datasets:
        manifest = manifests[dataset["id"]]
        adapter = resolve_extractor(dataset)
        if (
            dataset["version"] != manifest["version"]
            or adapter.name != manifest["adapter"]
            or adapter.version != manifest["adapter_version"]
            or dataset.get("options", {}) != manifest["options"]
        ):
            raise ValueError(
                "YAML settings differ from cached extraction: " + dataset["id"]
            )
        actual = [verify_file(dataset, path) for path in dataset["paths"]]
        if actual != manifest["artifacts"]:
            raise ValueError("Configured source files differ from extraction")


def assemble(args):
    """Extract, interpret and link selected inputs, then persist the prepared network.

    Scientific decisions and property subjects are finalized by stage 3. Stage 4
    receives only its network bundle and cannot read or reinterpret source files.
    """
    if args.output.exists():
        raise ValueError("Choose a new run directory")
    datasets = load_datasets(args.config, args.datasets)
    reconstruct = args.mode == "reconstruct"
    if reconstruct:
        from decision_cache.bundle import verify
        from decision_cache.contract import datasets as cache_datasets

        manifest = verify(args.decision_cache)
        if cache_datasets(args.config, args.datasets)[1] != manifest["datasets"]:
            raise ValueError("Decision cache requires exactly the pinned datasets")
    target = Postgres(args)
    assert_empty(target)
    if target.query("SELECT to_regnamespace('mofs_network') IS NOT NULL") != "f":
        raise ValueError("Target already contains a network")
    args.output.mkdir(parents=True)
    status = dict(
        status="running",
        mode=("source_decision_reconstruction" if reconstruct else "research_network"),
        release_eligible=False,
        identity_model="Framework",
        steps={},
    )
    started = time.monotonic()
    try:
        if args.reuse_extraction:
            inputs = [args.reuse_extraction / d["id"] for d in datasets]
            manifests = {
                d["id"]: load(p / "manifest.json") for d, p in zip(datasets, inputs)
            }
            verify_configuration(datasets, manifests)
        else:
            extraction = module("extraction_cli", BASE / "1_Extraction/extract.py")
            location = args.output / "1_Extraction"
            command = [
                "run",
                "--config",
                str(args.config),
                "--output",
                str(location),
                "--workers",
                str(args.workers),
                "--datasets",
                args.datasets,
            ]
            if extraction.main(command):
                raise RuntimeError("Extraction failed")
            inputs = [location / d["id"] for d in datasets]
        status["steps"]["extraction"] = [str(p) for p in inputs]
        interpretation = args.output / "2_Interpretation"
        interpretation.mkdir()
        summaries = {}
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            pending = {}
            for definition, directory in zip(datasets, inputs):
                key = definition["id"]
                evidence = definition.get("interpretation_evidence")
                future = pool.submit(
                    interpret,
                    directory,
                    interpretation / key,
                    evidence_path=inside(definition["root"], evidence)
                    if evidence
                    else None,
                    mapping_path=interpretation_mapping(definition),
                    enrichment=definition.get("interpretation", {}).get(
                        "enrichment", True
                    ),
                )
                pending[future] = key
            for future in as_completed(pending):
                result = future.result()
                summaries[pending[future]] = result["counts"]
        status["steps"]["interpretation"] = summaries
        write_json(args.output / "run.json", status)
        analysis = module("analysis_cli", BASE / "3_Analysis_and_Linking/analyze.py")
        location = args.output / "3_Analysis_and_Linking"
        if reconstruct:
            from decision_cache.replay import run as replay_decisions

            status["steps"]["analysis"] = replay_decisions(
                [interpretation / d["id"] for d in datasets],
                args.decision_cache,
                args.config,
                location,
                workers=args.workers,
                selection=args.datasets,
            )
        else:
            status["steps"]["analysis"] = analysis.run(
                [interpretation / d["id"] for d in datasets],
                location,
                geometry=args.geometry,
                source_roots={d["id"]: d["root"] for d in datasets},
                comparison_cache=args.comparison_cache,
                preparation_cache=getattr(args, "preparation_cache", None),
                comparison_compatibility=getattr(
                    args, "comparison_compatibility", None
                ),
                max_pairs=args.max_pairs,
                comparison_sites=getattr(args, "max_comparison_sites", 2000),
                timeout=args.timeout,
                features_config=getattr(args, "features_config", None),
                workers=args.workers,
                catalogue=not getattr(args, "network_only", False),
                framework_registry=getattr(args, "framework_registry", None),
            )
        write_json(args.output / "run.json", status)
        builder = module("network_loader", BASE / "4_Database/loaders/network.py")
        status["steps"]["database"] = builder.run(
            target, location, args.output / "4_Database"
        )
        if getattr(args, "reference_db", None):
            from validation.network import compare

            reference = copy.copy(args)
            reference.dbname = args.reference_db
            status["comparison"] = compare(
                target,
                Postgres(reference),
                args.output / "comparison.json",
                workers=min(args.workers, 2),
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


def plan(mode="research"):
    """Describe fresh execution and its remaining scientific coverage boundaries."""
    if mode == "reconstruct":
        return dict(
            mode="source_decision_reconstruction",
            identity_model="Framework",
            inputs="Exact original datasets plus a verified decision cache",
            stages=["extract", "interpret", "replay links and derived results", "load"],
            coordinates="Read from original sources; absent from decision cache",
            comparisons="None; Framework IDs and link evidence are replayed",
            validation="All three network tables must match the frozen analysis",
            release_eligible=False,
            limitation="Parity with a frozen analysis, not yet with the older release",
        )
    return dict(
        mode="research_network",
        release_eligible=False,
        stages=[
            "1_Extraction",
            "2_Interpretation",
            "3_Analysis_and_Linking",
            "4_Database",
        ],
        inputs="Configured source files and interpretation rules; no database required",
        caches="Optional verified extraction, feature and pair-comparison outputs",
        output="Source records, structures, observations and typed evidence links",
        grouping=(
            "Structure-backed numerical Framework IDs; full-refcode reference groups "
            "or directly tested structural anchors, without transitive merging"
        ),
        workers=(
            "--workers bounds each phase; numerical libraries use one thread per worker"
        ),
        limits="Pilot defaults; set pair and feature budgets for a full run",
    )
