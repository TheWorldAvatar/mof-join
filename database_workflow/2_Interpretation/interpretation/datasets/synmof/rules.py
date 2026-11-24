"""Interpret SynMOF procedure conditions and reported structural references."""

from interpretation.claims import (
    identifiers,
    label,
    publication_text,
    reference,
    scalar,
)
from interpretation.datasets.core import enrich_links, interpret_metadata

VERSION = "5"


def interpret_fields(output, fields, table):
    """Keep SynMOF-A's CoRE references separate from publication-derived candidates."""
    if "ASR-public" in table["locator"]:
        interpret_metadata(output, fields, table)
    if any(k in fields for k in ("temperature_Celsius", "time_h", "Yield_Percent")):
        output["record_type"] = "procedure"
    identifiers(
        output,
        fields,
        {
            "CCDC": "ccdc_deposition",
            "CCDC_dep_num": "ccdc_deposition",
            "formula": "formula_literal",
            "product": "reported_product_name",
        },
    )
    for key in ("reference", "Reference", "Source"):
        if key in fields:
            label(output, fields, key, "publication_evidence")
    for key, prop, unit, conversion, raw_unit in (
        ("temperature_Celsius", "synthesis_temperature", "K", (1, 273.15), "°C"),
        ("time_h", "synthesis_duration", "h", (1, 0), "h"),
        ("Yield_Percent", "synthesis_yield", "%", (1, 0), "%"),
    ):
        scalar(
            output,
            fields,
            key,
            prop,
            unit,
            {"subject": "procedure", "method": "source_reported"},
            conversion,
            raw_unit,
            nonnegative=True,
        )
    return


def enrich(output, fields, table):
    """Add CoRE ancestry and publication-text candidates."""
    filename = fields.get("filename", fields.get("file_name"))
    if "SynMOF_A.csv" in table["locator"]:
        reference(output, filename, "filename", "core2019", "reported_source_structure")
    if "ASR-public" in table["locator"]:
        enrich_links(output, fields, table, "core2019")
    for key in ("reference", "Reference", "Source"):
        publication_text(output, fields.get(key), key)
