"""Rebuild source topology, element counts and query-interface prerequisites."""

import csv
import hashlib

from replay_runtime import copy, query, source_path
from restore_parts import columns, completed, done
from restore_reported import compare


def main():
    """Run this reconstruction component against the configured target."""
    if not completed("source_topology"):
        path = source_path(
            ("starting_datasets/core2019/topologies_individual_with_domains.tsv")
        )
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        if sha != ("9505b899aa9eca41af7d986ab4cef420367d0b782dc6af5a610f0a8a485800f2"):
            raise ValueError("Source topology changed")
        with path.open(newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            rows = [
                [i]
                + [
                    r[k]
                    for k in [
                        "filename",
                        "ring_cutoff",
                        "topology",
                        "catenated_copies",
                        "refcode",
                    ]
                ]
                for i, r in enumerate(reader, 1)
            ]
        copy(
            "mofs_source_data.core2019_topology",
            columns("mofs_source_data.core2019_topology"),
            rows,
            "restore_source_topology",
        )
        query(
            (
                "INSERT INTO "
                "mofs_source_data.imports(source,sha256,source_rows) "
                "VALUES('core2019_topology','"
            )
            + sha
            + "',10024)"
        )
        done("source_topology", compare("mofs_source_data.core2019_topology"))
    if not completed("element_presence"):
        query(
            (
                "INSERT INTO mofs.element_presence SELECT "
                "framework_id,representation_id,e.key,e.value::bigint "
                "FROM mofs.representations CROSS JOIN LATERAL "
                "jsonb_each_text(composition_json::jsonb)e"
            )
        )
        done("element_presence", compare("mofs.element_presence"))
    if not completed("query_spacegroups"):
        query(
            (
                "INSERT INTO mofs_source_data.spacegroup_numbers\n "
                "SELECT DISTINCT "
                "l.entity_id,r.payload_json::jsonb#>>'{info,symmetry,spa"
                "cegroup_number}','source_record_metadata'\n FROM "
                "mofs.records r JOIN mofs.record_links l ON "
                "l.record_id=r.id JOIN mofs.entries e USING(entity_id) "
                "JOIN mofs.accepted_entries a USING(entity_id)\n WHERE "
                "e.source='qmof' AND "
                "r.payload_json::jsonb#>>'{info,symmetry,spacegroup_numb"
                "er}' IS NOT NULL ON CONFLICT DO NOTHING;"
            )
        )
        done("query_spacegroups", compare("mofs_source_data.spacegroup_numbers"))
    if not completed("reference_index"):
        query("REFRESH MATERIALIZED VIEW mofs_release.reference_index")
        done("reference_index", compare("mofs_release.reference_index"))
        done("reference_frameworks", compare("mofs_release.reference_frameworks"))


if __name__ == "__main__":
    main()
