"""Hydrate review-case descriptions from current source rows and saved case bindings."""

import json
import re

from replay_runtime import cached, copy, query
from restore_parts import columns, compare_cache, completed, done, supplement


def main():
    """Run this reconstruction component against the configured target."""
    if not completed("review_cases"):
        history = {
            r["case_id"]: r["candidate_framework_ids"]
            for r in supplement("historical_review_candidates")
        }
        expected = list(cached("review_cases"))
        ids = ",".join(("'" + b["entity_id"] + "'" for b in expected))
        entries = {
            r["entity_id"]: r
            for line in query(
                "SELECT row_to_json(t) FROM mofs.entries t WHERE entity_id IN ("
                + ids
                + ")"
            ).splitlines()
            if (r := json.loads(line))
        }
        {
            r[0]: r[1]
            for line in query(
                (
                    "SELECT json_build_array(key,json_agg(framework_id)) "
                    "FROM mofs.identifiers WHERE kind='refcode' GROUP BY key"
                )
            ).splitlines()
            if (r := json.loads(line))
        }
        sources = {
            r[0]: json.loads(r[1])
            for line in query(
                (
                    "SELECT json_build_array(l.entity_id,r.payload_json) "
                    "FROM mofs.record_links l JOIN mofs.records r ON "
                    "r.id=l.record_id WHERE l.entity_id IN ("
                )
                + ids
                + (") AND l.entity_id LIKE 'qmof:%' AND r.payload_json::jsonb ? 'info'")
            ).splitlines()
            if (r := json.loads(line))
        }
        cols = columns("mofs_clean.review_cases")

        def rows():
            for b in expected:
                e = entries[b["entity_id"]]
                if b["category"] == "unresolved_core_filename":
                    ref = re.match("^([A-Z]{6}(?:[0-9]{2})?)", e["native_key"])[1]
                    b.update(
                        candidate=ref,
                        evidence=dict(
                            filename=e["native_key"],
                            candidate_materials=history[b["case_id"]],
                            decision="review; no identifier or grouping changed",
                        ),
                    )
                elif b["category"] == "mixed_qmof_provenance":
                    b.update(
                        candidate=None,
                        evidence=dict(
                            provider_synthesized=sources[b["entity_id"]]["info"].get(
                                "synthesized"
                            ),
                            native_key=e["native_key"],
                            name=e["display_name"],
                            decision="keep unresolved; no grouping changed",
                        ),
                    )
                else:
                    raise ValueError("Unknown review rule")
                yield [b[k] for k in cols]

        copy("mofs_clean.review_cases", cols, rows(), "restore_reviews")
        done(
            "review_cases",
            compare_cache("review_cases", "mofs_clean.review_cases", ["case_id"]),
        )


if __name__ == "__main__":
    main()
