"""Describe source-local CIF identifiers without parsing coordinates."""

from interpretation.common import identifier


def filename_claim(event):
    """Retain the complete CIF stem, including preparation and variant suffixes."""
    locator = event["locator"].rsplit("!", 1)[-1].rsplit("/", 1)[-1]
    if not locator.lower().endswith(".cif"):
        return []
    return [
        identifier(
            "source_name", locator[:-4], "@cif_filename", "candidate", "structure"
        )
    ]


def claims(event, adapter):
    """Delegate file-role interpretation to the configured dataset interpreter."""
    return adapter.structure_claims(event)
