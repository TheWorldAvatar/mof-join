"""Verify complete extraction events before retaining reported source records."""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "1_Extraction"))
from adapters.validation import verified_sources as verified_extractions


def verified_sources(root):
    """Return complete event files, checking their recorded content hashes.

    The extraction manifest also records the source archive hashes and reader
    version. Reuse is an explicit checkpoint; a changed source requires a new
    extraction. This function does not reinterpret source values.
    """
    base = Path(__file__).resolve().parents[2]
    with (base / "1_Extraction/source_checksums.tsv").open(newline="") as handle:
        locked = {
            row["file"]: row["sha256"] for row in csv.DictReader(handle, delimiter="\t")
        }
    sources = verified_extractions(root)
    for _, info in sources:
        for artifact in info["artifacts"]:
            if locked.get(artifact["file"]) != artifact["sha256"]:
                raise ValueError(
                    "Source differs from pinned release: " + artifact["file"]
                )
    expected_sources = {
        "arc",
        "bio",
        "boyd",
        "core2019",
        "core2025",
        "csd",
        "mofsimplify",
        "mofxdb",
        "nist",
        "park",
        "qmof",
        "synmof",
        "ws24",
    }
    if {info["dataset"] for _, info in sources} != expected_sources:
        raise ValueError("Revised release requires all 13 pinned source extractions")
    return sources
