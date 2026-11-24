"""Distinguish biocompatibility component observations from MOF records."""

from interpretation.claims import label

VERSION = "5"


def interpret_fields(output, fields, table):
    """Keep molecule/metal toxicity on its component, without framework transfer."""
    component = "Canonical SMILES" in fields or "Metal" in fields
    if component:
        output["record_type"] = "component_property_record"
    for key in ("Toxicity Value", "Toxicity", "Category", "Confidence", "Metal"):
        label(
            output,
            fields,
            key,
            key,
            "provider_reported",
            subject="component" if component else "source_record",
            unit="unspecified",
            transferable_to_framework=False,
        )
    return
