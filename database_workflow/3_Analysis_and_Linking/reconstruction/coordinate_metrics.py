"""Replay the pinned metric calculation for hydrogen-incomplete coordinate models."""

import collections
import json
import subprocess
import zlib

from pymatgen.core import Element, Lattice
from replay_runtime import ENV, PSQL, copy, query


def main():
    """Run this reconstruction component against the configured target."""
    query(
        (
            "CREATE UNLOGGED TABLE "
            "trial.recomputed_partial_metrics(representation_id "
            "text,volume_a3 double precision,density_g_cm3 double "
            "precision)"
        )
    )

    def rows():
        p = subprocess.Popen(
            PSQL + ["-Atq", "-v", "FETCH_COUNT=100", "-f", "-"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=ENV,
            text=True,
        )
        p.stdin.write(
            (
                "BEGIN READ ONLY; SELECT "
                "json_build_array(representation_id,encode(coordinate_pa"
                "yload,'hex')) FROM mofs.representations WHERE "
                "quality<>'previous_ordered_model'; COMMIT;"
            )
        )
        p.stdin.close()
        for line in p.stdout:
            rid, raw = json.loads(line)
            data = json.loads(zlib.decompress(bytes.fromhex(raw)))
            count = collections.Counter(
                (data["labels"][k].split(":")[0] for k in data["kinds"])
            )
            volume = Lattice.from_parameters(*data["cell"]).volume
            density = (
                sum((Element(e).atomic_mass * n for e, n in count.items()))
                * 1.6605390666
                / volume
            )
            yield (rid, volume, float(density))
        if p.wait():
            raise RuntimeError(p.stderr.read())

    copy(
        "trial.recomputed_partial_metrics",
        ["representation_id", "volume_a3", "density_g_cm3"],
        rows(),
        "recomputed_partial_metrics",
    )
    query(
        (
            "UPDATE mofs.representations r SET "
            "volume_a3=p.volume_a3,density_g_cm3=p.density_g_cm3 "
            "FROM trial.recomputed_partial_metrics p WHERE "
            "p.representation_id=r.representation_id"
        )
    )


if __name__ == "__main__":
    main()
