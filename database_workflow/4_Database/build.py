#!/usr/bin/env python3
"""Load analysis output or reconstruct a saved PostgreSQL release."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support.project import BASE


def main(argv=None):
    """Dispatch database commands without mixing fresh and saved-release inputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=["network", "replay", "curated", "revised", "check", "validate"],
        help=(
            "network loads stage 3; curated/revised reconstruct saved releases; "
            "check verifies saved inputs; validate checks a built release"
        ),
    )
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in {"-h", "--help"}:
        parser.print_help()
        return 0
    args = parser.parse_args(argv[:1])
    options = argv[1:]
    if args.command == "network":
        from loaders.network import main as load_network

        return load_network(options)
    if args.command == "replay":
        from loaders.replay import main as load_replay

        return load_replay(options)
    if args.command in {"curated", "revised"}:
        sys.path.insert(0, str(BASE))
        from workflow import main as workflow

        return workflow(["run", "--mode", args.command, *options])
    if args.command == "validate":
        from validation.commands import main as validate

        return validate(options)
    from reconstruction.commands import main as saved_release

    return saved_release(["check", *options])


if __name__ == "__main__":
    sys.exit(main())
