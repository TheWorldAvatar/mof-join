"""Interpret CSD accession and crystallographic provenance claims."""

import re

from interpretation.claims import identifiers, label, scalar
from interpretation.common import identifier, lookup, number
from interpretation.structures import filename_claim

VERSION = "7"


def interpret_fields(output, fields, table):
    """Preserve full refcodes, disorder and coordinate availability independently."""
    if fields.get("record_kind") == "stored_csd_pores":
        for field, prop, unit in (
            ("pore_limiting_diameter", "pore_limiting_diameter", "angstrom"),
            ("max_pore_diameter", "largest_cavity_diameter", "angstrom"),
            ("total_surface_area", "surface_area_per_cell", "angstrom^2"),
            ("total_geometric_volume", "geometric_pore_volume", "angstrom^3"),
            ("num_percolated_dimensions", "pore_dimensionality", "1"),
        ):
            obs = scalar(
                output,
                fields,
                "values." + field,
                prop,
                unit,
                dict(
                    method="CCDC_stored_pore_properties",
                    subject="source_structure_record",
                    csd_version=fields.get("csd_version"),
                    source_cif_sha256=fields.get("source_cif_sha256"),
                ),
                nonnegative=True,
            )
            if obs and not (
                fields.get("source_cif_matches") is True
                and fields.get("csd_version_matches") is True
            ):
                obs.update(value=None, status="source_snapshot_mismatch")
            pld = number(lookup(fields, "values.pore_limiting_diameter"))
            lcd = number(lookup(fields, "values.max_pore_diameter"))
            if obs and field in {"pore_limiting_diameter", "max_pore_diameter"}:
                if pld is not None and lcd is not None and pld > lcd + 1e-6:
                    obs.update(value=None, status="diameter_order_unresolved")
            if obs and field == "num_percolated_dimensions":
                if obs["value"] not in (0, 1, 2, 3):
                    obs.update(value=None, status="invalid_dimension")
    identifiers(
        output,
        fields,
        {"ccdc_number": "ccdc_deposition", "ccdc_numbers": "ccdc_deposition"},
    )
    for key in (
        "has_3d_structure",
        "has_disorder",
        "temperature",
        "pressure",
        "spacegroup_symbol",
        "r_factor",
    ):
        label(output, fields, key, key, "CSD_export")
    return


def structure_claims(event):
    """Bind full CSD export filenames to their refcodes without shortening families."""
    claims = filename_claim(event)
    if claims and re.fullmatch(r"[A-Z]{6}(?:\d{2})?", claims[0]["value"]):
        claims.append(
            identifier(
                "csd_refcode",
                claims[0]["value"],
                "@cif_filename",
                "reported",
                "structure",
            )
        )
    return claims
