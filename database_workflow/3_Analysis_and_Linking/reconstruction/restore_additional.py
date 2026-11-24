"""Restore omitted linkage audits and hydrate their provider fields from source rows."""

import json
import re

from replay_runtime import cached, copy, query
from restore_parts import columns, compare_cache, completed, done, supplement
from restore_reported import compare


def main():
    """Run this reconstruction component against the configured target."""
    for name, table in [
        ("prior_structural_relationships", "mofs.prior_structural_relationships"),
        ("source_policies", "mofs.source_policies"),
        ("observation_exclusion_counts", "mofs.observation_exclusions"),
    ]:
        if not completed(name):
            cols = columns(table)
            copy(
                table,
                cols,
                ([r[k] for k in cols] for r in supplement(name)),
                "restore_" + name,
            )
            done(name, compare(table))
    if not completed("source_releases"):
        manifests = {r["release_id"]: r for r in supplement("release_manifests")}
        cols = columns("mofs.source_releases")
        copy(
            "mofs.source_releases",
            cols,
            (
                [dict(r, **manifests[r["release_id"]])[k] for k in cols]
                for r in cached("source_releases")
            ),
            "restore_source_releases",
        )
        done(
            "source_releases",
            compare_cache("source_releases", "mofs.source_releases", ["release_id"]),
        )
    if not completed("core_import_audit"):
        sources = {
            r[0]: json.loads(r[1])
            for line in query(
                (
                    "SELECT json_build_array(id,payload_json) FROM "
                    "mofs.records WHERE table_id IN(811,812,813,814)"
                )
            ).splitlines()
            if (r := json.loads(line))
        }
        cols = columns("mofs.core2025_import_audit")

        def rows():
            for r in supplement("core_import_decisions"):
                r["origin"], r["subset"] = r["source_key"].split(":")[:2]
                p = sources[r["record_id"]]
                ref = (
                    p.get("refcode", r["source_key"].split(":", 2)[2])
                    if isinstance(p, dict)
                    else r["source_key"].split(":", 2)[2]
                )
                match = (
                    re.fullmatch(
                        (
                            "([A-Z]{6}(?:\\d{2})?)(?:_(?:ASR|FSR|[Ii][Oo][Nn])(?:_pac"
                            "man)?)?"
                        ),
                        str(ref),
                    )
                    if r["origin"] == "csd"
                    else None
                )
                r["refcode"] = match[1] if match else None
                yield [r[k] for k in cols]

        query("TRUNCATE mofs.core2025_import_audit")
        copy("mofs.core2025_import_audit", cols, rows(), "restore_core_import_audit")
        done("core_import_audit", compare("mofs.core2025_import_audit"))
    if not completed("core_field_issues"):
        sources = {
            r[0]: (json.loads(r[1]), r[2])
            for line in query(
                (
                    "SELECT json_build_array('core2025:'||a.source_key,r.pay"
                    "load_json,p.density_g_cm3) FROM "
                    "mofs.core2025_import_audit a JOIN mofs.records r ON "
                    "r.id=a.record_id LEFT JOIN mofs.representations p "
                    "USING(representation_id)"
                )
            ).splitlines()
            if (r := json.loads(line))
        }

        def rows():
            for b in supplement("core_field_decisions"):
                p, rho = sources[b["entity_id"]]
                field = b["field"]
                raw = (
                    p.get(field)
                    if field in p
                    else p.get("Zeopp", {}).get(
                        field.removeprefix("Zeopp.").replace(" (Å)", "")
                    )
                )
                yield (
                    b["entity_id"],
                    field,
                    b["reason"],
                    json.dumps(
                        raw, sort_keys=True, separators=(",", ":"), ensure_ascii=False
                    ),
                )

        query("TRUNCATE mofs.core2025_field_issues")
        copy(
            "mofs.core2025_field_issues",
            columns("mofs.core2025_field_issues"),
            rows(),
            "restore_core_field_issues",
        )
        done("core_field_issues", compare("mofs.core2025_field_issues"))


if __name__ == "__main__":
    main()
