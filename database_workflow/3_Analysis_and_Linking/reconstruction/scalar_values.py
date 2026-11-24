"""Recover scalar values from source fields and local analysis results."""

import collections
import gzip
import json
import math
import subprocess
import sys
import time

from replay_runtime import CODE, ENV, PSQL, ROOT, cached, copy, query

sys.path.insert(0, str(CODE / "2_Interpretation"))
from interpretation.common import lookup
from interpretation.datasets.park.rules import CONDITIONS


def recover(source, field, unit, route, payload, headers):
    """Apply explicit field mappings and whitelisted unit conversions."""
    fields = dict(zip(headers, payload)) if isinstance(payload, list) else payload
    if not isinstance(fields, dict):
        raise ValueError("source_not_object")
    if route == "derive_density_from_source":
        pairs = [
            ("VSA (m^2/cm^3)", "GSA (m^2/g)"),
            ("VSA", "GSA"),
            ("POAV_vol_frac", "GPOAV (cm^3/g)"),
            ("POAV_vol_frac", "GPOAV"),
            ("PONAV_vol_frac", "GPONAV (cm^3/g)"),
            ("PONAV_vol_frac", "GPONAV"),
        ]
        for a, b in pairs:
            try:
                av = float(fields[a])
                bv = float(fields[b])
                if av > 0 and bv > 0 and math.isfinite(av) and math.isfinite(bv):
                    return av / bv
            except (KeyError, TypeError, ValueError):
                pass
        raise ValueError("no_positive_density_ratio")
    value = lookup(fields, field) if field else None
    scale, offset = (1.0, 0.0)
    if source == "park" and field in CONDITIONS and isinstance(value, dict):
        conversion = CONDITIONS[field][2].get(value.get("Unit"))
        value = value.get("Value")
        if conversion is None:
            raise ValueError("unsupported_park_unit")
        scale, offset = conversion
    elif source == "arc" and field == "hoa/kcal/mol" and (unit == "kJ/mol"):
        scale = 4.184
    elif source == "synmof" and field == "temperature_Celsius" and (unit == "K"):
        offset = 273.15
    elif (
        source == "mofsimplify"
        and field in ("assigned_T_decomp (°C)", "ANN_predicted_T_decomp (°C)")
        and (unit == "K")
    ):
        offset = 273.15
    elif (
        source == "core2025"
        and field in ("Thermal_stability (℃)", "stability.thermal")
        and (unit == "K")
    ):
        offset = 273.15
    if isinstance(value, bool):
        raise ValueError("boolean_value")
    v = float(value) * scale + offset
    if not math.isfinite(v):
        raise ValueError("nonfinite")
    return v


def load_bindings():
    """Load the saved binding schema into the private reconstruction workspace."""
    query(
        (
            "CREATE UNLOGGED TABLE trial.scalar_bindings(id "
            "bigint,record_id bigint,entity_id text,source "
            "text,field text,unit text,route text); CREATE UNLOGGED "
            "TABLE trial.scalar_values(id bigint,value double "
            "precision,unit text,route text);"
        )
    )

    def rows():
        for r in cached("observation_bindings"):
            yield (
                r["observation_id"],
                r["record_id"],
                r["entity_id"],
                r["entity_id"].split(":")[0],
                r["effective_field"],
                r["unit"],
                r["recovery_route"],
            )

    copy(
        "trial.scalar_bindings",
        ["id", "record_id", "entity_id", "source", "field", "unit", "route"],
        rows(),
        "all_scalar_bindings",
    )
    query(
        (
            "SET maintenance_work_mem='256MB'; SET "
            "max_parallel_maintenance_workers=2; CREATE INDEX "
            "trial_scalar_record ON "
            "trial.scalar_bindings(record_id); ANALYZE "
            "trial.scalar_bindings;"
        )
    )


def source_values():
    """Read each source row once and apply its selected numeric recipes."""
    sql = (
        "SET work_mem='128MB'; SET "
        "max_parallel_workers_per_gather=2;\n COPY (WITH wanted "
        "AS (\n SELECT "
        "record_id,json_agg(json_build_array(id,source,field,uni"
        "t,route)) asks\n FROM trial.scalar_bindings WHERE "
        "record_id IS NOT NULL\n   AND route <> "
        "'local_analysis_cache' GROUP BY record_id),\n pointers "
        "AS (\n SELECT base_record_id record_id,dataset,row_id "
        "FROM trial.reported_bindings WHERE base_record_id IS "
        "NOT NULL\n UNION ALL SELECT record_id,'core2025',row_id "
        "FROM trial.core_source_map WHERE scope IN "
        "('csd/CR','si/CR'))\n SELECT "
        "json_build_object('record_id',w.record_id,'asks',w.asks"
        ",'payload',r.payload_json,'headers',t.headers)\n FROM "
        "wanted w JOIN pointers p USING(record_id)\n JOIN "
        "trial.raw_records r ON r.dataset=p.dataset AND "
        "r.row_id=p.row_id\n JOIN trial.tables t ON "
        "t.dataset=r.dataset AND t.table_id=r.table_id\n ) TO "
        "STDOUT;"
    )
    sql = sql.replace("COPY (WITH", "WITH").replace(" ) TO STDOUT;", ";")
    errors = collections.Counter()
    examples = []
    n = 0
    start = time.monotonic()
    with (ROOT / "scalar_source_read.log").open("w") as log:
        p = subprocess.Popen(
            PSQL + ["-Atq", "-c", sql],
            stdout=subprocess.PIPE,
            stderr=log,
            text=True,
            env=ENV,
        )
        try:
            for line in p.stdout:
                r = json.loads(line)
                payload = json.loads(r["payload"])
                for oid, source, field, unit, route in r["asks"]:
                    try:
                        value = recover(
                            source, field, unit, route, payload, r["headers"]
                        )
                    except (ValueError, TypeError, KeyError) as exc:
                        errors[source + ":" + str(exc)] += 1
                        if len(examples) < 40:
                            examples.append(
                                dict(id=oid, source=source, field=field, error=str(exc))
                            )
                        continue
                    n += 1
                    yield (oid, value, unit, route)
            if p.wait():
                raise RuntimeError((ROOT / "scalar_source_read.log").read_text())
        finally:
            if p.poll() is None:
                p.terminate()
                p.wait()
    (ROOT / "scalar_source_replay.json").write_text(
        json.dumps(
            dict(
                values=n,
                errors=dict(errors),
                examples=examples,
                seconds=time.monotonic() - start,
            ),
            indent=2,
        )
    )


def volume_values():
    """Recover exact API cell volumes from the separately supplied source export."""
    from replay_runtime import SOURCE_EXPORTS

    pending = {
        r["entity_id"]: r
        for line in query(
            (
                "SELECT row_to_json(t) FROM (SELECT id,entity_id,unit "
                "FROM trial.scalar_bindings WHERE "
                "route='derive_volume_from_source_lattice')t"
            )
        ).splitlines()
        if (r := json.loads(line))
    }
    by_ref = {
        r["native_key"]: pending[r["entity_id"]]
        for r in cached("entries")
        if r["entity_id"] in pending
    }
    with gzip.open(SOURCE_EXPORTS / "csd_cell_metadata.jsonl.gz", "rt") as stream:
        for line in stream:
            source = json.loads(line)
            if source["refcode"] in by_ref:
                binding = by_ref.pop(source["refcode"])
                yield (
                    binding["id"],
                    source["cell_volume"],
                    binding["unit"],
                    "derive_volume_from_source_lattice",
                )
    if by_ref:
        raise ValueError("Missing source cell metadata")


def main():
    """Run this reconstruction component against the configured target."""
    time.monotonic()
    load_bindings()
    copy(
        "trial.scalar_values",
        ["id", "value", "unit", "route"],
        source_values(),
        "recovered_source_values",
    )
    copy(
        "trial.scalar_values",
        ["id", "value", "unit", "route"],
        (
            (r["observation_id"], r["value"], r["unit"], "local_analysis_cache")
            for r in cached("calculated_observations")
        ),
        "replayed_calculated_values",
    )
    copy(
        "trial.scalar_values",
        ["id", "value", "unit", "route"],
        volume_values(),
        "recovered_lattice_volumes",
    )
    query(
        (
            "CREATE UNIQUE INDEX trial_scalar_values_id ON "
            "trial.scalar_values(id); ANALYZE trial.scalar_values"
        )
    )


if __name__ == "__main__":
    main()
