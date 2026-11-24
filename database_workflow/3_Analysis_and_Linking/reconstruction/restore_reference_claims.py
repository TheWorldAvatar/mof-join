"""Rebuild reported reference links from fresh provider metadata and saved rules."""

import json
import sys

from replay_runtime import CODE, ROOT, cached, copy, query
from restore_parts import columns, compare_cache, completed, done


def main():
    """Run this reconstruction component against the configured target."""
    sys.path[:0] = [
        str(CODE / "3_Analysis_and_Linking"),
        str(CODE / "2_Interpretation"),
    ]
    from linking import reference_links as rules

    def rows(sql):
        return [
            json.loads(line)
            for line in query("SELECT row_to_json(t) FROM (" + sql + ")t").splitlines()
        ]

    if not completed("reference_claims"):
        indexes = rules.reference_indexes(
            rows("SELECT * FROM mofs_reported.csd"),
            rows(
                (
                    "SELECT DISTINCT n.label,substring(i.key FROM 5 FOR 6) "
                    "AS family FROM mofs.names n JOIN mofs.identifiers i "
                    "USING(framework_id) WHERE i.key ~ "
                    "'^CSD:[A-Z]{6}([0-9]{2})?$' AND length(n.label)<=60"
                )
            ),
        )
        generated = {}
        for row in rules.park_links(
            rows(
                (
                    "SELECT DISTINCT "
                    "product_id,product_label,paper_doi,metals FROM "
                    "mofs_reported.park WHERE duplicate_of IS NULL ORDER BY "
                    "product_id,product_label,paper_doi,metals"
                )
            ),
            indexes,
        ):
            generated[tuple(row[:7])] = row
        for row in rules.nist_links(
            rows(
                (
                    "SELECT row_id,adsorbent_key,adsorbent_name,paper_doi "
                    "FROM mofs_reported.nist_curves"
                )
            ),
            indexes,
        ):
            generated[tuple(row[:7])] = row
        for r in rows(
            (
                "SELECT row_id,refcode,assessment FROM "
                "mofs_reported.synmof WHERE refcode IS NOT NULL"
            )
        ):
            row = (
                "synmof",
                r["row_id"],
                r["refcode"],
                "full_refcode",
                "source_reported_reference",
                "high",
                "provider_refcode",
                dict(assessment=r["assessment"]),
            )
            generated[tuple(row[:7])] = row
        cols = columns("mofs_reported.links")
        missing = []
        selected = []
        for b in cached("reference_claims"):
            key = tuple((b[k] for k in cols[:-1]))
            if key not in generated:
                missing.append(b)
            else:
                selected.append(generated[key])
        (ROOT / "progress/reference_link_replay.json").write_text(
            json.dumps(
                dict(generated=len(generated), selected=len(selected), missing=missing),
                indent=2,
            )
        )
        if missing:
            raise ValueError(("Missing reference links", len(missing)))
        copy("mofs_reported.links", cols, selected, "restore_reference_links")
        done(
            "reference_claims",
            compare_cache("reference_claims", "mofs_reported.links", cols[:-1]),
        )


if __name__ == "__main__":
    main()
