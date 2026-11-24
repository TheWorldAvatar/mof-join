"""Recover stored CSD pore observations from the licensed source export."""

import gzip
import hashlib
import json

from replay_runtime import SOURCE_EXPORTS, cached, copy, source_path
from restore_parts import columns, compare_cache, done


def main():
    """Run this reconstruction component against the configured target."""
    path = source_path("starting_datasets/csd/stored_pores_CSD601.jsonl")
    manifest = json.loads(path.with_suffix(".manifest.json").read_text())
    if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["sha256"]:
        raise ValueError("Source pore export checksum mismatch")
    source = {r["refcode"]: r for line in path.open() if (r := json.loads(line))}
    volumes = {
        r["refcode"]: r["cell_volume"]
        for line in gzip.open(SOURCE_EXPORTS / "csd_cell_metadata.jsonl.gz", "rt")
        if (r := json.loads(line))
    }
    units = dict(
        pore_limiting_diameter="angstrom",
        max_pore_diameter="angstrom",
        total_surface_area="angstrom^2",
        total_geometric_volume="angstrom^3",
        num_percolated_dimensions="dimensionless",
    )
    cols = columns("mofs_recovered.pore_observations")

    def rows():
        for b in cached("recovered_pore_bindings"):
            r = source[b["refcode"]]
            if not r["source_cif_matches"] or not r["csd_version_matches"]:
                raise ValueError("Pore source no longer matches the frozen crystal")
            context = dict(
                inputs_sha256=b["input_sha256"],
                api_version=r["api_version"],
                csd_version=r["csd_version"],
                method="CCDC stored calculated pore properties",
                units=units,
                historical_settings=None,
                fresh_calculations_allowed=False,
                assignment_scope="material_reference",
                sanitization_is_admission_gate=False,
                refcode=r["refcode"],
                source_field=b["source_field"],
                cif_sha256=r["source_cif_sha256"],
                pore_volume_exceeds_cell_flag=r["values"].get(
                    "total_geometric_volume", 0
                )
                > volumes[r["refcode"]] * 1.01,
            )
            b.update(value=r["values"][b["source_field"]], context=context)
            yield [b[k] for k in cols]

    copy("mofs_recovered.pore_observations", cols, rows(), "restore_recovered_pores")
    done(
        "recovered_pores",
        compare_cache(
            "recovered_pore_bindings",
            "mofs_recovered.pore_observations",
            ["assertion_id"],
        ),
    )


if __name__ == "__main__":
    main()
