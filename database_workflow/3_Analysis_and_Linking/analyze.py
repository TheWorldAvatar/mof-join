#!/usr/bin/env python3
"""Build a source-preserving connection network and evaluate structural links."""

import argparse
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [
    str(BASE / "2_Interpretation"),
    str(Path(__file__).resolve().parent),
]
from linking.candidates import discover
from linking.network import assemble
from linking.structural import run as compare_structures
from runtime.files import digest, write_json


def code_inventory():
    """Bind grouping and interpretation hooks to the exact analysis implementation."""
    files = list(Path(__file__).parent.rglob("*.py"))
    files += list((BASE / "2_Interpretation/interpretation").rglob("*.py"))
    return {str(p.relative_to(BASE)): digest(p) for p in sorted(files)}


def run(
    inputs,
    output,
    build_network=True,
    geometry="off",
    source_roots=None,
    comparison_cache=None,
    max_pairs=10000,
    timeout=30,
    features_config=None,
    network_extensions=(),
    workers=1,
    catalogue=False,
    framework_registry=None,
    comparison_sites=2000,
    preparation_cache=None,
    comparison_compatibility=None,
):
    """Create a new analysis directory; preserve a failure marker on errors."""
    code_before = code_inventory()
    if not 1 <= workers <= 24:
        raise ValueError("Use 1–24 workers")
    output = Path(output)
    if features_config and not build_network:
        raise ValueError("Feature calculations require network assembly")
    inputs = [Path(p) for p in inputs]
    output.mkdir(parents=True, exist_ok=False)
    try:
        result = dict(
            schema_version=2,
            status="complete",
            discovery=discover(inputs, output),
            scope="Candidate discovery; no transitive material merges",
        )
        result["candidate_sha256"] = digest(output / "candidate_groups.jsonl.gz")
        result["relationship_sha256"] = {
            name: digest(output / name)
            for name in (
                "relationship_claims.jsonl.gz",
                "relationship_candidates.jsonl.gz",
            )
        }
        if build_network:
            comparisons, structural = compare_structures(
                inputs,
                output,
                geometry,
                source_roots,
                comparison_cache,
                max_pairs,
                timeout,
                features_config,
                workers,
                catalogue,
                comparison_sites,
                preparation_cache,
                comparison_compatibility,
            )
            result["structural_analysis"] = structural
            network = assemble(
                inputs,
                output,
                comparisons,
                extensions=network_extensions,
                catalogue=catalogue,
                framework_registry=framework_registry,
            )
            network.update(
                schema_version=1,
                status="complete",
                code_sha256=code_before,
                inputs=result["discovery"]["datasets"],
                structural_analysis=structural,
                tables={
                    name: dict(
                        file=name + ".jsonl.gz",
                        rows=network["counts"].get(name, 0),
                        sha256=digest(output / "network" / (name + ".jsonl.gz")),
                    )
                    for name in ("entities", "links", "observations")
                },
            )
            for source in inputs:
                manifest = json.loads((source / "manifest.json").read_text())
                expected = result["discovery"]["datasets"][manifest["dataset"]]
                if (
                    digest(source / "manifest.json")
                    != expected["input_manifest_sha256"]
                    or digest(source / "interpreted.jsonl.gz")
                    != expected["interpretation_sha256"]
                ):
                    raise ValueError("Interpretation changed during network assembly")
            if code_inventory() != code_before:
                raise ValueError("Analysis code changed during execution")
            write_json(output / "network/manifest.json", network)
            result["network"] = network
            result["scope"] = (
                "Connection network; explicit evidence levels; "
                "no transitive material merges"
            )
        write_json(output / "manifest.json", result)
        return result
    except BaseException as error:
        write_json(output / "FAILED.json", {"error": str(error)})
        raise


def main():
    """Run analysis for all interpreted dataset folders beneath --input."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--geometry", choices=["off", "reuse", "compare", "inventory"], default="off"
    )
    parser.add_argument("--source-root", type=Path, default=BASE)
    parser.add_argument("--comparison-cache", type=Path)
    parser.add_argument("--preparation-cache", type=Path)
    parser.add_argument("--comparison-compatibility", type=Path)
    parser.add_argument("--features-config", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--catalogue", action="store_true")
    parser.add_argument("--framework-registry", "--material-registry", type=Path)
    parser.add_argument("--max-pairs", type=int, default=10000)
    parser.add_argument("--max-comparison-sites", type=int, default=2000)
    parser.add_argument("--timeout", type=float, default=30)
    args = parser.parse_args()
    inputs = sorted(p.parent for p in args.input.glob("*/manifest.json"))
    if not inputs:
        parser.error("No interpretation manifests found")
    roots = {
        json.loads((p / "manifest.json").read_text())["dataset"]: args.source_root
        for p in inputs
    }
    print(
        json.dumps(
            run(
                inputs,
                args.output,
                geometry=args.geometry,
                source_roots=roots,
                comparison_cache=args.comparison_cache,
                preparation_cache=args.preparation_cache,
                comparison_compatibility=args.comparison_compatibility,
                max_pairs=args.max_pairs,
                comparison_sites=args.max_comparison_sites,
                timeout=args.timeout,
                features_config=args.features_config,
                workers=args.workers,
                catalogue=args.catalogue,
                framework_registry=args.framework_registry,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
