"""Interpret reported Park product labels and top-level synthesis conditions."""

import re

from interpretation.claims import identifiers, label, publication_text
from interpretation.common import quantity
from interpretation.normalization import (
    compact,
    digest,
    doi,
    metals,
    reported_number,
    usable_name,
)

VERSION = "5"

# Provider unit labels are matched explicitly; unknown labels are not stripped.
CONDITIONS = {
    "temperature": (
        "synthesis_temperature",
        "K",
        {"K": (1, 0), "K1.0": (1, 0), "°C": (1, 273.15), "°C1.0": (1, 273.15)},
    ),
    "time": (
        "synthesis_duration",
        "h",
        {
            "h": (1, 0),
            "h1.0": (1, 0),
            "days1.0": (24, 0),
            "minutes1.0": (1 / 60, 0),
            "minute1.0": (1 / 60, 0),
            "weeks1.0": (168, 0),
            "s1.0": (1 / 3600, 0),
        },
    ),
    "property.yield": ("synthesis_yield", "%", {"%": (1, 0), "%1.0": (1, 0)}),
}


def condition(field, raw):
    """Interpret one Value/Unit pair as a procedure condition, retaining context."""
    property_name, unit, conversions = CONDITIONS[field]
    if isinstance(raw, dict):
        value, raw_unit = raw.get("Value"), raw.get("Unit")
    else:
        value, raw_unit = raw, None
    observation = quantity(
        property_name,
        value,
        raw_unit,
        unit,
        conversions.get(raw_unit) if isinstance(raw_unit, str) else None,
        field,
        {"subject": "procedure", "method": "source_reported", "raw_condition": raw},
    )
    value = observation["value"]
    if value is not None:
        invalid = value < 0 or (field == "temperature" and value == 0)
        invalid = invalid or (field == "property.yield" and value > 100)
        if invalid:
            observation.update(value=None, status="invalid_range")
    return observation


def interpret_fields(output, fields, table):
    """Extract labels, publication claims and conditions without assigning a MOF.

    Product names may describe non-MOF products. A publication DOI is evidence
    about a procedure's source, not a unique structure identifier. Operation-level
    conditions retain their operation; precursor formulae are not product formulae.
    """
    metadata = fields.get("metadata")
    if isinstance(metadata, dict) and fields.get("doi") and metadata.get("doi"):
        if fields["doi"] != metadata["doi"]:
            output["issues"].append("conflicting_publication_doi_claims")
    for field in ("temperature", "time"):
        if field in fields:
            output["observations"].append(condition(field, fields[field]))
            output["recognized_fields"].append(field)
    properties = fields.get("property")
    if isinstance(properties, dict) and "yield" in properties:
        output["observations"].append(condition("property.yield", properties["yield"]))
        output["partially_interpreted_fields"].append("property")
    identifiers(
        output,
        fields,
        {
            "formula": "formula_literal",
            "CCDC": "ccdc_deposition",
            "COD": "cod_deposition",
        },
    )
    for key in ("M_precursor", "O_precursor", "S_precursor"):
        label(
            output,
            fields,
            key,
            "precursor",
            "reported_procedure",
            not_product_composition=True,
        )
    operations = fields.get("operation")
    if isinstance(operations, list):
        output["partially_interpreted_fields"].append("operation")
        for index, operation in enumerate(operations):
            if not isinstance(operation, dict):
                continue
            for item in operation.get("condition") or []:
                if not isinstance(item, dict):
                    continue
                kind = {"Temperature": "temperature", "Time": "time"}.get(
                    item.get("Property")
                )
                if kind:
                    obs = condition(kind, item)
                    obs["field"] = f"operation.{index}.condition"
                    obs["context"].update(
                        operation_index=index, operation_name=operation.get("name")
                    )
                    output["observations"].append(obs)
    for key in ("reference", "Reference", "Source"):
        if key in fields:
            label(output, fields, key, "publication_evidence")
    output["issues"].append("product_structure_not_assigned")
    return


def enrich(output, fields, table):
    """Read explicit deposition clues in supplied reference text."""
    for key in ("reference", "Reference", "Source"):
        publication_text(output, fields.get(key), key)


def procedure(row, row_id, seen):
    """Retain one procedure, flag exact duplicates and interpret stated units."""
    checksum = digest(row)
    duplicate = seen.get(checksum)
    seen.setdefault(checksum, row_id)
    paper = doi(row.get("doi"))
    label = str(row.get("name") or row.get("symbol") or "").strip()
    product = digest([paper or row_id, label or row_id])
    elements = metals(compact(row.get("M_precursor", [])))
    temp = row.get("temperature")
    temp_k = None
    if isinstance(temp, dict):
        value = reported_number(temp.get("Value"))
        unit = str(temp.get("Unit", "")).lower()
        if value is not None and unit in {"k", "k1.0"}:
            temp_k = value
        elif value is not None and unit in {"c", "c1.0", "°c", "°c1.0", "celsius"}:
            temp_k = value + 273.15
    flags = []
    if not elements:
        flags.append("no_metal_detected_in_metal_precursors")
    if not usable_name(label):
        flags.append("name_not_a_global_identifier")
    if re.fullmatch(
        r"\d{2}-(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", label, re.I
    ):
        flags.append("possible_spreadsheet_date_conversion")
    return (row_id, product, paper, label, temp_k, elements, flags, duplicate)
