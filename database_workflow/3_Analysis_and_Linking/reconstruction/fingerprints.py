"""Compare reconstructed rows with retained hashes, without an old database."""

import hashlib
import json
import subprocess
import tempfile

from replay_runtime import CACHE, ENV, PSQL


def fingerprint(table, where=""):
    """Expand coordinates and encode the pinned cell and site representation."""
    command = PSQL
    sql = (
        (
            "BEGIN READ ONLY; SET LOCAL work_mem='128MB'; SET LOCAL "
            "max_parallel_workers_per_gather=0; SELECT "
            "encode(sha256(convert_to(row_to_json(t)::text,'UTF8')),"
            "'hex') h FROM "
        )
        + table
        + " t "
        + where
        + " ORDER BY h; COMMIT;"
    )
    n = 0
    h = hashlib.sha256()
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(
            command + ["-Atq", "-v", "FETCH_COUNT=1000", "-f", "-"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=err,
            env=ENV,
        )
        try:
            p.stdin.write(sql.encode())
            p.stdin.close()
            for b in p.stdout:
                h.update(b)
                n += 1
            if p.wait():
                err.seek(0)
                raise RuntimeError(err.read().decode())
        finally:
            if p.poll() is None:
                p.terminate()
                p.wait()
    return {"rows": n, "sha256": h.hexdigest()}


KEYS = {
    "mofs.records": "direct_record_parity",
    "mofs_reported.rows": "reported_row_parity",
    "mofs_reported.csd_models": "csd_models",
    "mofs.identifiers": "identifiers",
    "mofs.prior_structural_relationships": "prior_structural_relationships",
    "mofs.source_policies": "source_policies",
    "mofs.observation_exclusions": "observation_exclusion_counts",
    "mofs_context.arc_conditions": "arc_conditions",
    "mofs.core2025_import_audit": "core_import_audit",
    "mofs.core2025_field_issues": "core_field_issues",
    "mofs_source_data.core2019_topology": "source_topology",
    "mofs.element_presence": "element_presence",
    "mofs_release.reference_index": "reference_index",
    "mofs_release.reference_frameworks": "reference_frameworks",
    "mofs_reported.sources": "reported_source_manifests",
    "mofs.observations": "full_parity_mofs.observations",
    "mofs.representations": "full_parity_mofs.representations",
    "mofs.excluded_frameworks": "excluded_frameworks",
    "mofs.excluded_representations": "excluded_representations",
    "mofs_quality.coordinate_equivalences": "coordinate_equivalences",
    "mofs_quality.entry_representation_candidates": "entry_representation_candidates",
    "mofs_quality.withheld_observations": "withheld_observations",
    "mofs_recovered.imports": "build_metadata_mofs_recovered_imports",
    "mofs_release.build_info": "build_metadata_mofs_release_build_info",
    "mofs_clean.build_info": "build_metadata_mofs_clean_build_info",
    "mofs_context.build_info": "build_metadata_mofs_context_build_info",
    "mofs_quality.build_info": "build_metadata_mofs_quality_build_info",
    "mofs_links.build_info": "build_metadata_mofs_links_build_info",
}


def compare_table(table, where=""):
    """Fail on missing expectations or any full-row digest/count difference."""
    expected = json.loads((CACHE / "fingerprints.json").read_text())[
        KEYS.get(table, table)
    ]
    actual = fingerprint(table, where)
    if actual != expected:
        raise ValueError((table, actual, expected))
    return dict(actual=actual, expected=expected, matches=True)
