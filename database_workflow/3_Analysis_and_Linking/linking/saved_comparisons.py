"""Import earlier model references without asserting new coordinate equality."""

from collections import defaultdict

from linking.network import identity, read_rows


def import_comparisons(network, path):
    """Retain audited comparisons on their original, explicitly qualified models.

    Source-byte matches connect these model references to the selected CIFs.
    They do not claim that a newly parsed model has identical coordinates.
    """
    if path is None:
        return
    by_hash = defaultdict(list)
    for node, row in network.endpoints.items():
        by_hash[row["sha256"]].append(node)
    representations = {}
    for row in read_rows(path):
        if row["kind"] == "structure":
            targets = by_hash.get(row["source_sha256"], [])
            if not targets:
                continue
            node = identity(
                "saved_representation",
                row["representation_id"],
                row["coordinate_sha256"],
            )
            representations[row["representation_id"]] = node
            network.entity(
                node,
                "saved_representation",
                dict(
                    row,
                    coordinate_payload_in_bundle=False,
                    binding_scope=(
                        "Source bytes; model quality and hydrogen policy retained"
                    ),
                ),
            )
            for target in targets:
                network.edge(
                    node,
                    target,
                    "derived_from_source_bytes",
                    "reported",
                    dict(source_sha256=row["source_sha256"]),
                )
        elif row["kind"] == "assertion":
            left = representations.get(row["left_representation"])
            right = representations.get(row["right_representation"])
            if left and right:
                network.edge(left, right, row["relation"], row["status"], row)
                network.counts["saved_comparisons_bound"] += 1
            else:
                network.counts["saved_comparisons_outside_selected_structures"] += 1
