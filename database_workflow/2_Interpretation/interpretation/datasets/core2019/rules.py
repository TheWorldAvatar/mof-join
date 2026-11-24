"""Interpret CoRE 2019 labels and selected geometry fields with explicit units."""

import math

from interpretation.common import number, quantity
from interpretation.datasets.core import enrich_links, interpret_metadata

VERSION = "5"


def density(fields, context):
    """Interpret cm3_g as density only when available area ratios support it.

    Volumetric area divided by gravimetric area has density units. Every testable
    ASA/NASA ratio must agree with the field within 1%. Untestable or conflicting
    values remain unresolved; the misleading source header is retained.
    """
    raw = fields["cm3_g"]
    value = number(raw)
    checks = {}
    for prefix in ("ASA", "NASA"):
        volume = number(fields.get(prefix + "_m2_cm3"))
        mass = number(fields.get(prefix + "_m2_g"))
        if volume is not None and mass is not None and volume > 0 and mass > 0:
            ratio = volume / mass
            if math.isfinite(ratio) and ratio > 0:
                checks[prefix] = ratio
    output = quantity("crystal_density", raw, None, "g/cm^3", (1, 0), "cm3_g", context)
    output["evidence"] = {"area_ratios": checks, "relative_tolerance": 0.01}
    output["unit_basis"] = "dimensional_check"
    if value is None or value <= 0:
        output.update(value=None, status="invalid_or_missing_density")
    elif not checks:
        output.update(value=None, status="unresolved_density_unit")
    elif not all(abs(value - ratio) <= 0.01 * abs(ratio) for ratio in checks.values()):
        output.update(value=None, status="density_dimension_conflict")
    if output["status"] != "interpreted":
        output.update(unit=None, candidate_unit="g/cm^3")
    return output


def interpret_fields(output, fields, table):
    """Read source labels and primary geometry tables without merging structures."""
    interpret_metadata(output, fields, table)
    name = fields.get("filename")
    # Table role is defined by the extraction adapter; other tables stay readable.
    if table["role"] != "primary":
        return
    output["record_type"] = "structure_property_record"
    context = {
        "subject": "source_structure_record",
        "method": "provider_reported_geometry",
        "structure_name": name,
        "processing_label": fields.get("Extension"),
        "table": table["locator"],
    }
    if "cm3_g" in fields:
        output["observations"].append(density(fields, context))
        output["recognized_fields"].append("cm3_g")
    return


def enrich(output, fields, table):
    """Propose links to provider-reported CSD and topology references."""
    enrich_links(output, fields, table, "core2019")
