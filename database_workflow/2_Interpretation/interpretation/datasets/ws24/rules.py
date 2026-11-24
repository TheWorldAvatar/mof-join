"""Interpret WS24 references, construction provenance and stability context."""

import re

from interpretation.claims import identifiers, label, publication_text, reference

VERSION = "5"


def interpret_fields(output, fields, table):
    """Distinguish experimental references from modified or constructed templates."""
    identifiers(
        output,
        fields,
        {
            "CCDC_dep_num": "ccdc_deposition",
            "MOF_name": "material_name",
            "file_name": "source_name",
        },
    )
    text = fields.get("Source")
    if isinstance(text, str):
        label(output, fields, "Source", "structure_provenance")
    for key in (
        "stability_label",
        "water_stability_label",
        "acid",
        "base",
        "boiling",
        "acid_label",
        "base_label",
        "boiling_label",
        "confidence",
        "temperature",
        "exposure time",
        "method(s) used to check stability",
        (
            "Burtch label (1=unstable; 2=low kinetic stability; "
            "3=high kinetic stability; 4=thermodynamic stability)"
        ),
    ):
        label(
            output,
            fields,
            key,
            key,
            "provider_stability_assessment",
            context_table=table["locator"],
        )
    return


def enrich(output, fields, table):
    """Extract deposition and construction clues from the source narrative."""
    text = fields.get("Source")
    if isinstance(text, str):
        publication_text(output, text, "Source")
        lower = text.casefold()
        modified = "changed the metal" in lower or "metal substitut" in lower
        constructed = "pormake" in lower or "constructed" in lower
        relation = (
            "metal_substituted_from"
            if modified
            else (
                "constructed_using_template" if constructed else "reported_source_file"
            )
        )
        for name in re.findall(r"([\w().+_-]+)\.cif\b", text):
            reference(
                output,
                name,
                "Source",
                "ws24",
                relation,
                full_source_text=text,
                reference_is_template=modified or constructed,
            )
        if modified or constructed:
            label(
                output,
                {"Source": text},
                "Source",
                "representation_origin",
                "source_statement",
                origin="computationally_modified" if modified else "constructed",
            )
