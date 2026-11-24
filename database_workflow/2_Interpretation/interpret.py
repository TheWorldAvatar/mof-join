#!/usr/bin/env python3
"""Interpret a dataset's extracted records with explicit source rules."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from interpretation.runner import run


def main(argv=None):
    """Run interpretation for one extraction directory; return a CLI exit status."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--adapter", default="auto")
    parser.add_argument(
        "--evidence", type=Path, help="Cited publication evidence JSONL"
    )
    parser.add_argument(
        "--mapping", type=Path, help="YAML field definitions for this dataset"
    )
    parser.add_argument(
        "--no-enrichment",
        action="store_true",
        help="Read field meanings and checks, without extra linking clues",
    )
    args = parser.parse_args(argv)
    try:
        result = run(
            args.input,
            args.output,
            args.adapter,
            args.evidence,
            args.mapping,
            not args.no_enrichment,
        )
        print(json.dumps(result, indent=2))
        return 0
    except Exception as error:
        print("Error: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
