"""Check cached CSD cell volumes against the supplied CIF lattice parameters."""

import argparse
import gzip
import json
import math
import re
import sys
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from support.project import write_json

CELL = re.compile(
    r"^_cell_(length_[abc]|angle_alpha|angle_beta|angle_gamma)\s+(\S+)", re.M
)


def check(cache, sources, output):
    """Compare every cached volume; retain the original cached precision."""
    pending = {}
    with gzip.open(cache, "rt") as stream:
        for line in stream:
            row = json.loads(line)
            refcode = json.loads(row["context_json"])["refcode"]
            if refcode in pending:
                raise ValueError("Duplicate CSD volume refcode: " + refcode)
            pending[refcode] = row["value"]
    total, checked, maximum = len(pending), 0, 0.0
    exceptions = []
    for path in sorted(sources.glob("entries-*.zip")):
        with ZipFile(path) as archive:
            for name in archive.namelist():
                refcode = Path(name).stem
                if not name.endswith(".cif") or refcode not in pending:
                    continue
                expected = pending.pop(refcode)
                try:
                    parameters = {
                        k: float(v.split("(")[0])
                        for k, v in CELL.findall(archive.read(name).decode())
                    }
                    a, b, c = (parameters["length_" + x] for x in "abc")
                    ca, cb, cg = (
                        math.cos(math.radians(parameters["angle_" + x]))
                        for x in ("alpha", "beta", "gamma")
                    )
                    volume = (
                        a
                        * b
                        * c
                        * math.sqrt(1 + 2 * ca * cb * cg - ca * ca - cb * cb - cg * cg)
                    )
                    error = abs(volume - expected) / expected
                    maximum = max(maximum, error)
                    checked += 1
                    if error > 1e-9:
                        exceptions.append(dict(refcode=refcode, relative_error=error))
                except (KeyError, ValueError, ZeroDivisionError) as error:
                    exceptions.append(dict(refcode=refcode, error=str(error)))
    result = dict(
        cached=total,
        checked=checked,
        tolerance_relative=1e-9,
        maximum_relative_error=maximum,
        missing_source_cifs=sorted(pending),
        exceptions=exceptions,
        all_agree=checked == total and not exceptions,
        exact_cached_values_preserved=True,
    )
    write_json(output, result)
    print(json.dumps({k: v for k, v in result.items() if k != "exceptions"}))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    check(args.cache, args.sources, args.output)
