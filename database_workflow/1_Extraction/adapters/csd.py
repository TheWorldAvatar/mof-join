#!/usr/bin/env python3
"""Export stored CCDC pore properties for an independently verified CSD snapshot."""

import argparse
import gzip
import hashlib
import json
import math
import re
import time
from collections import Counter
from pathlib import Path

FIELDS = {
    "pore_limiting_diameter": "angstrom",
    "max_pore_diameter": "angstrom",
    "total_surface_area": "angstrom^2",
    "total_geometric_volume": "angstrom^3",
    "num_percolated_dimensions": "1",
}


def digest(path):
    """Verify the extraction stream without loading it into memory."""
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024**2), b""):
            value.update(block)
    return value.hexdigest()


def forbid_calculation(*args, **kwargs):
    """Never replace unavailable stored properties with a fresh calculation."""
    raise RuntimeError("Only stored CCDC properties may be retrieved")


def read_entry(reader, refcode, expected_sha, version_matches):
    """Bind stored values to the exact CIF export; record absent/error outcomes."""
    result = dict(
        refcode=refcode,
        record_kind="stored_csd_pores",
        values={},
        expected_cif_sha256=expected_sha,
        csd_version_matches=version_matches,
    )
    try:
        entry = reader.entry(refcode)
        result["source_cif_sha256"] = hashlib.sha256(
            entry.to_string("cif").encode()
        ).hexdigest()
        result["source_cif_matches"] = result["source_cif_sha256"] == expected_sha
        calculated = entry.calculated_properties
        analyser = calculated.pore_analyser if calculated is not None else None
        if analyser is None:
            result["status"] = "stored_properties_absent"
        else:
            errors = {}
            for field in FIELDS:
                try:
                    value = getattr(analyser, field)
                    if (
                        not isinstance(value, (float, int))
                        or not math.isfinite(value)
                        or value < 0
                    ):
                        raise ValueError("Missing, nonfinite or negative stored value")
                    result["values"][field] = value
                except Exception as error:
                    errors[field] = str(error)
            result.update(errors=errors, status="partial" if errors else "recovered")
    except Exception as error:
        result.update(status="error", error=str(error))
    return result


def main():
    """Run under the licensed CCDC interpreter; emit a new source file and manifest."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extraction", type=Path, required=True)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = args.extraction / "records.jsonl.gz"
    manifest = json.loads((args.extraction / "manifest.json").read_text())
    if manifest.get("dataset") != "csd" or manifest.get("status") != "complete":
        parser.error("Use a completed CSD extraction")
    if digest(source) != manifest["event_file_sha256"]:
        raise ValueError("CSD extraction checksum mismatch")
    import ccdc
    from ccdc.descriptors import CrystalDescriptors
    from ccdc.io import EntryReader, csd_version

    CrystalDescriptors.PoreAnalyser._initialize_calculator = forbid_calculation
    version = str(csd_version(return_current_version=True))
    reader = EntryReader("CSD")
    seen = {}
    counts = Counter()
    started = time.monotonic()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    if args.output.exists() or partial.exists():
        raise FileExistsError("Choose a new export path")
    with (
        gzip.open(source, "rt", encoding="utf-8") as stream,
        partial.open("x", encoding="utf-8") as out,
    ):
        for line in stream:
            row = json.loads(line)
            if row["kind"] != "structure":
                continue
            name = row["locator"].rsplit("!", 1)[-1].rsplit("/", 1)[-1]
            refcode = name.removesuffix(".cif")
            if not re.fullmatch(r"[A-Z]{6}(?:\d{2})?", refcode):
                continue
            if refcode in seen:
                if seen[refcode] != row["sha256"]:
                    raise ValueError("Conflicting CIF exports for " + refcode)
                continue
            seen[refcode] = row["sha256"]
            result = read_entry(
                reader, refcode, row["sha256"], version == args.expected_version
            )
            result.update(
                csd_version=version, api_version=ccdc.__version__, units=FIELDS
            )
            out.write(json.dumps(result, allow_nan=False) + "\n")
            counts[result["status"]] += 1
            counts["matching_cif"] += int(result.get("source_cif_matches", False))
            if len(seen) % 1000 == 0:
                out.flush()
                print(
                    json.dumps(
                        dict(
                            records=len(seen),
                            counts=dict(counts),
                            seconds=time.monotonic() - started,
                        )
                    ),
                    flush=True,
                )
    partial.rename(args.output)
    args.output.with_suffix(".manifest.json").write_text(
        json.dumps(
            dict(
                file=args.output.name,
                sha256=digest(args.output),
                records=len(seen),
                counts=dict(counts),
                elapsed_seconds=time.monotonic() - started,
                input_sha256=manifest["event_file_sha256"],
                csd_version=version,
                api_version=ccdc.__version__,
                policy="stored_properties_only",
            ),
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
