#!/usr/bin/env python3
"""Freeze or verify coordinate-free Framework linking decisions and derived results."""

import argparse
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [
    str(BASE / stage)
    for stage in ("1_Extraction", "2_Interpretation", "3_Analysis_and_Linking")
]
from decision_cache.bundle import freeze, verify


def main(argv=None):
    """Create a standalone decision package from a completed Framework analysis."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    save = sub.add_parser("freeze")
    save.add_argument("--analysis", type=Path, required=True)
    save.add_argument("--interpretation", type=Path, required=True)
    save.add_argument("--config", type=Path, required=True)
    save.add_argument("--datasets", default="all")
    save.add_argument("--output", type=Path, required=True)
    check = sub.add_parser("check")
    check.add_argument("--input", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "check":
        result = verify(args.input)
    else:
        inputs = sorted(p.parent for p in args.interpretation.glob("*/manifest.json"))
        result = freeze(args.analysis, inputs, args.config, args.output, args.datasets)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
