"""Probe source-field recovery on one example per observed mapping signature."""

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "2_Interpretation"))
from interpretation.common import lookup
from interpretation.datasets.park.rules import CONDITIONS
from reconstruction.network_contract import CALCULATED_METHODS
from reconstruction.network_export import read
from support.connection import connection_options
from support.postgres import Postgres
from support.project import write_json

from validation.compare_snapshot import Snapshot

QUERY = """
WITH signatures AS (
 SELECT split_part(entity_id,':',1) source,property,field,method,rule_id,unit,raw_unit,
        context_json::jsonb->>'field' AS context_field,
        min(observation_id) example_id,count(*) observations
 FROM mofs.observations WHERE record_id IS NOT NULL
 GROUP BY 1,2,3,4,5,6,7,8
)
SELECT s.*,o.record_id,o.value,o.context_json,
       r.payload_json,t.headers_json,t.locator
FROM signatures s JOIN mofs.observations o ON o.observation_id=s.example_id
JOIN mofs.records r ON r.id=o.record_id
JOIN mofs.source_tables t ON t.id=r.table_id
ORDER BY s.source,s.property,s.field,s.method
"""


def probe(row):
    """Check exact field retrieval without guessing conversions or nested paths."""
    source = json.loads(row.pop("payload_json"))
    headers = json.loads(row.pop("headers_json"))
    context = json.loads(row.pop("context_json"))
    expected = row.pop("value")
    field = context.get("field") if row["field"] == "@added" else row["field"]
    row["effective_field"] = field
    if (field is None or field == "derived_density") and row[
        "method"
    ] in CALCULATED_METHODS:
        row["probe"] = "calculated_result_cache"
        return row
    if field is None:
        row["probe"] = "requires_specific_reader"
        return row
    if isinstance(source, list):
        matches = [i for i, name in enumerate(headers) if name == field]
        exists = len(matches) == 1 and matches[0] < len(source)
        value = source[matches[0]] if exists else None
    elif isinstance(source, dict):
        value = lookup(source, field)
        exists = value is not None
    else:
        exists, value = False, None
    row["probe"] = "requires_specific_reader"
    if exists:
        row["probe"] = "field_found_transformation_needed"
        scale, offset = 1, 0
        if row["source"] == "park" and field in CONDITIONS:
            if isinstance(value, dict):
                raw_unit = value.get("Unit")
                value = value.get("Value")
                conversion = CONDITIONS[field][2].get(raw_unit)
                if conversion is None:
                    return row
                scale, offset = conversion
        elif (row["raw_unit"], row["unit"]) == ("kcal/mol", "kJ/mol"):
            scale = 4.184
        elif row["raw_unit"] in ("°C", "degC") and row["unit"] == "K":
            offset = 273.15
        row["recipe"] = dict(field=field, scale=scale, offset=offset)
        try:
            if math.isclose(
                float(value) * scale + offset, expected, rel_tol=1e-12, abs_tol=1e-12
            ):
                row["probe"] = "source_value_match"
        except (TypeError, ValueError):
            pass
    return row


def run(args):
    """Record diagnostic examples, not a claim of collection-wide value parity."""
    snapshot = Snapshot(Postgres(args))
    try:
        examples = [probe(row) for row in read(snapshot, QUERY)]
    finally:
        snapshot.close()
    counts = {}
    for row in examples:
        counts[row["probe"]] = counts.get(row["probe"], 0) + 1
    result = dict(
        scope="One minimum-ID example per source/property/field/method/rule/unit/"
        "raw-unit/context-field signature",
        full_value_replay=False,
        signatures=len(examples),
        signature_counts=counts,
        examples=examples,
    )
    write_json(args.reports / "property_recipe_probe.json", result)
    print(json.dumps(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    connection_options(parser)
    run(parser.parse_args())
