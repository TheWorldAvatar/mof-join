"""Minimum structure requirements shared by material admission checks."""

import json
import math
from functools import lru_cache


@lru_cache(maxsize=None)
def is_metal(symbol):
    """Use the same element classification as the curated structure selection."""
    from pymatgen.core.periodic_table import Element

    return Element(symbol).is_metal


def exclusion_reason(row):
    """Return a reason for rejection, or None for a usable MOF candidate.

    Unknown dimensionality remains unknown. A missing hydrogen position alone
    does not reject an otherwise usable, explicitly labelled heavy-atom model.
    This minimum gate does not establish material identity or prove MOF chemistry.
    """
    if row.get("status") != "ordered_expanded" or not row.get("payload_sha256"):
        return "unusable_coordinates"
    try:
        volume = float(row["volume"])
        if not math.isfinite(volume) or volume <= 0 or int(row["sites"]) < 1:
            return "invalid_cell_or_sites"
        composition = row["composition"]
        if isinstance(composition, str):
            composition = json.loads(composition)
        elements = {element for element, n in composition.items() if float(n) > 0}
        if "C" not in elements:
            return "no_carbon"
        if not any(is_metal(element) for element in elements):
            return "no_metal"
    except (KeyError, TypeError, ValueError, AttributeError):
        return "unresolved_composition_or_cell"
    if row.get("dimension_status") == "no_periodic_component":
        return "no_periodic_component"
    return None
