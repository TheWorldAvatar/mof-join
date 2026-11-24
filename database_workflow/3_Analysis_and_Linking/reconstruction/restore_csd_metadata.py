"""Rehydrate licensed source metadata and the independently cached recovery audit."""

import gzip
import json

from replay_runtime import SOURCE_EXPORTS, cached, copy, query, source_path
from restore_parts import columns, compare_cache, completed, done, supplement


def main():
    """Run this reconstruction component against the configured target."""
    cells = {
        r["refcode"]: r
        for line in gzip.open(SOURCE_EXPORTS / "csd_cell_metadata.jsonl.gz", "rt")
        if (r := json.loads(line))
    }
    if len(cells) != 139931:
        raise ValueError("Incomplete source metadata")
    if not completed("csd_recovery_entries"):
        source = {
            r["refcode"]: r
            for line in source_path(
                "starting_datasets/csd/stored_pores_CSD601.jsonl"
            ).open()
            if (r := json.loads(line))
        }
        audit = {r["refcode"]: r for r in supplement("csd_recovery_audit")}
        pointers = {r["refcode"]: r for r in cached("csd_source_files")}
        typed = {
            r[0]: r[1]
            for line in query(
                (
                    "SELECT json_build_array(refcode,has_3d_structure) FROM "
                    "mofs_reported.csd"
                )
            ).splitlines()
            if (r := json.loads(line))
        }

        def rows():
            for b in cached("csd_calculation_bindings"):
                ref = b["refcode"]
                s = source[ref]
                a = audit[ref]
                p = pointers[ref]
                c = cells[ref]
                payload = dict(
                    a["local_metadata"],
                    refcode=ref,
                    status=s["status"],
                    values=s.get("values", {}),
                    errors=s.get("errors", {}),
                    cell_volume=c["cell_volume"],
                    has_disorder=c["has_disorder"],
                    has_3d_structure=typed[ref],
                    frozen_archive=p["artifact"].split("/")[-1],
                    frozen_cif_sha256=p["sha256"],
                    current_cif_sha256=s["source_cif_sha256"],
                    frozen_cif_matches=s["source_cif_matches"],
                    frozen_csd_version_matches=s["csd_version_matches"],
                    attachment_ready=b["attachment_ready"],
                )
                payload = {k: payload[k] for k in a["output_keys"]}
                yield (
                    b["refcode"],
                    b["framework_id"],
                    b["status"],
                    b["attachment_ready"],
                    payload,
                )

        copy(
            "mofs_recovered.csd_entries",
            columns("mofs_recovered.csd_entries"),
            rows(),
            "restore_csd_recovery_entries",
        )
        done(
            "csd_recovery_entries",
            compare_cache(
                "csd_calculation_bindings", "mofs_recovered.csd_entries", ["refcode"]
            ),
        )
    if not completed("exact_csd_scalar_volumes"):
        query(
            (
                "CREATE UNLOGGED TABLE IF NOT EXISTS "
                "trial.source_cell_volumes(refcode text PRIMARY "
                "KEY,value double precision); TRUNCATE "
                "trial.source_cell_volumes"
            )
        )
        copy(
            "trial.source_cell_volumes",
            ["refcode", "value"],
            ((r["refcode"], r["cell_volume"]) for r in cells.values()),
            "source_cell_volumes",
        )
        print(
            query(
                (
                    "UPDATE mofs.observations o SET value=c.value FROM "
                    "mofs.entries e,trial.source_cell_volumes c WHERE "
                    "o.entity_id=e.entity_id AND e.source='csd' AND "
                    "e.native_key=c.refcode AND o.method='stage07:CCDC API "
                    "cell metadata' AND o.property='cell_volume' AND "
                    "o.value IS DISTINCT FROM c.value"
                )
            ),
            flush=True,
        )
        done(
            "exact_csd_scalar_volumes",
            dict(source_rows=len(cells), route="pinned CSD601 API cell_volume"),
        )


if __name__ == "__main__":
    main()
