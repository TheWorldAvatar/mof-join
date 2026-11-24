"""Build the Framework release or explicitly run a fresh research analysis."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "4_Database"))
from support.project import BASE


def main(argv=None):
    """Build the Framework release by default; keep research output separate."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["plan", "run", "assemble", "rehearse"])
    parser.add_argument(
        "--mode",
        choices=["curated", "revised", "research", "replay", "reconstruct"],
        default="reconstruct",
        help=(
            "reconstruct reads pinned sources and saved links; "
            "research runs new analysis"
        ),
    )
    parser.add_argument("--config", type=Path, help="Dataset YAML for research mode")
    parser.add_argument("--decision-cache", type=Path)
    parser.add_argument(
        "--source-exports",
        type=Path,
        help="Pinned licensed CSD exports, separate from the cache",
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reuse-extraction", type=Path)
    parser.add_argument(
        "--base-ready",
        action="store_true",
        help="Revised mode: target is a copy of the accepted release",
    )
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--reference-db",
        help="Compare reconstructed content with this reference database",
    )
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--rehearsal-limit",
        type=int,
        default=64,
        help="Rehearsal only: maximum records per source/typed subject",
    )
    parser.add_argument("--dbname")
    parser.add_argument("--datasets", default="all")
    parser.add_argument(
        "--geometry", choices=["off", "reuse", "compare", "inventory"], default="off"
    )
    parser.add_argument("--comparison-cache", type=Path)
    parser.add_argument("--preparation-cache", type=Path)
    parser.add_argument("--comparison-compatibility", type=Path)
    parser.add_argument("--features-config", type=Path)
    parser.add_argument("--network-only", action="store_true")
    parser.add_argument("--framework-registry", "--material-registry", type=Path)
    parser.add_argument("--max-pairs", type=int, default=10000)
    parser.add_argument("--max-comparison-sites", type=int, default=2000)
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--host")
    parser.add_argument("--port")
    parser.add_argument("--username")
    parser.add_argument("--psql", default="psql")
    args = parser.parse_args(argv)
    args.service = None
    if args.mode == "curated" and (
        args.datasets != "all"
        or args.reuse_extraction
        or args.geometry != "off"
        or args.comparison_cache
        or args.preparation_cache
        or args.comparison_compatibility
        or args.features_config
        or args.network_only
        or args.framework_registry
        or (args.config is not None)
    ):
        parser.error(
            (
                "Curated replay uses the complete pinned release and "
                "saved IDs. New inputs, subsets and scientific "
                "recomputation require --mode research; research output "
                "is not an accepted release."
            )
        )
    if args.mode == "revised" and (
        args.datasets != "all"
        or args.geometry != "off"
        or args.config
        or args.framework_registry
        or args.comparison_cache
        or args.features_config
        or args.preparation_cache
        or args.comparison_compatibility
        or args.network_only
    ):
        parser.error(
            ("Revised reconstruction uses pinned inputs; use research for new science")
        )
    if args.mode == "replay" and (
        args.datasets != "all"
        or args.geometry != "off"
        or args.features_config
        or args.comparison_cache
        or args.preparation_cache
        or args.config
        or args.network_only
        or args.framework_registry
        or args.base_ready
        or args.resume
    ):
        parser.error(
            ("Replay uses all pinned sources and saved evidence; no new calculations")
        )
    if args.reference_db and args.mode not in {"replay", "research", "reconstruct"}:
        parser.error("--reference-db requires replay, research or reconstruct mode")
    if args.source_exports and args.mode != "reconstruct":
        parser.error("--source-exports requires --mode reconstruct")
    if args.decision_cache and args.mode != "reconstruct":
        parser.error("--decision-cache requires --mode reconstruct")
    if args.mode == "reconstruct":
        if not args.decision_cache:
            args.decision_cache = BASE / "output/reconstruction_cache"
        if (
            args.geometry != "off"
            or args.features_config
            or args.comparison_cache
            or args.preparation_cache
            or args.comparison_compatibility
            or args.framework_registry
            or args.network_only
            or args.base_ready
        ):
            parser.error("Reconstruct replays frozen decisions; no new comparisons")
    if args.mode in {"research", "reconstruct"} and args.config is None:
        args.config = BASE / "1_Extraction/datasets.yaml"
    if args.command not in {"plan", "rehearse"} and (
        not args.dbname or not args.output
    ):
        parser.error("run/assemble require --dbname and --output")
    if args.command == "rehearse" and (
        args.mode != "replay"
        or not args.output
        or args.rehearsal_limit < 1
        or (not args.host)
        or (not args.host.startswith("/tmp/mofs_replay_"))
    ):
        parser.error(
            (
                "Rehearse requires replay mode, an output, a positive "
                "limit and an isolated /tmp/mofs_replay_ PostgreSQL "
                "socket"
            )
        )
    if not 1 <= args.workers <= 24:
        parser.error("Use 1–24 stage workers")
    if args.max_pairs < 0 or args.timeout <= 0 or args.max_comparison_sites < 0:
        parser.error("Use a nonnegative pair budget and positive timeout")
    try:
        if args.mode == "reconstruct" and (
            not (args.decision_cache / "manifest.json").exists()
            or (args.decision_cache / "package.json").exists()
        ):
            from reconstruction.source_release import plan, run
        elif args.mode == "curated":
            from reconstruction.curated_pipeline import plan, run
        elif args.mode == "replay":
            from support.replay_workflow import plan, run

            if args.command == "rehearse":
                from support.replay_workflow import rehearse as run
            else:
                args.rehearsal_limit = 0
        elif args.mode == "revised":
            from reconstruction.revised_pipeline import plan, run
        else:
            from support.workflow import assemble as run
            from support.workflow import plan
        if args.command == "plan":
            if args.mode == "reconstruct" and (
                not (args.decision_cache / "manifest.json").exists()
                or (args.decision_cache / "package.json").exists()
            ):
                result = plan(args)
            else:
                result = plan(args.mode) if args.mode == "reconstruct" else plan()
        else:
            result = run(args)
        print(json.dumps(result, indent=2))
        return 0
    except Exception as error:
        print("Error: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
