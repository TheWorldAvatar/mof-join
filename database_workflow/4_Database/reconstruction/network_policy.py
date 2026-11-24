"""Reject provider payloads and undeclared fields in reconstruction caches."""

import math
import re

from reconstruction.network_contract import (
    CALCULATED_METHODS,
    COMPARISON_METRICS,
    FIELDS,
    FRAGMENT_COMMIT,
    FRAGMENT_FIELDS,
    GEOMETRY_METRICS,
    STRUCTURE_METRICS,
)

GEOMETRY_GROUPS = {
    "geometry",
    "strict_geometry",
    "coordinate_containment",
    "geometry_without_supercell",
}
NETWORK_METRICS = {"match", "status", "search", "mappings_attempted"}
FORBIDDEN = {
    "payload",
    "payload_json",
    "raw_json",
    "context_json",
    "context",
    "evidence",
    "evidence_json",
    "coordinate_payload",
    "coordinates",
    "frac_coords",
    "cart_coords",
    "lattice",
    "cif",
    "temperature",
    "temperature_k",
    "pressure",
    "uptake",
    "M_precursor",
    "O_precursor",
    "S_precursor",
    "adsorbates_json",
    "composition",
}
CIF_MARKERS = re.compile(r"_atom_site_(?:fract|cartn)_|_cell_length_[abc]", re.I)


def check_tree(value):
    """Reject embedded raw-payload keys and CIF text, including JSON in strings."""
    if isinstance(value, dict):
        illegal = FORBIDDEN.intersection(value)
        if illegal:
            raise ValueError("Forbidden embedded content: " + str(sorted(illegal)))
        for item in value.values():
            check_tree(item)
    elif isinstance(value, list):
        for item in value:
            check_tree(item)
    elif isinstance(value, str):
        if CIF_MARKERS.search(value):
            raise ValueError("CIF content is not permitted in the network")
        if value.lstrip().startswith(('{"', '[{"')):
            raise ValueError("Opaque JSON strings are not permitted")


def check_metrics(table, value):
    """Allow only declared comparison measurements, without arbitrary proof blobs."""
    if not isinstance(value, dict):
        raise ValueError("Expected a comparison metric object")
    allowed = (
        set(STRUCTURE_METRICS)
        if table == "structural_relationships"
        else (set(COMPARISON_METRICS) | GEOMETRY_GROUPS | {"network"})
    )
    if set(value) - allowed:
        raise ValueError("Unknown comparison metrics")
    for group in GEOMETRY_GROUPS | {"network"}:
        if group in value:
            permitted = NETWORK_METRICS if group == "network" else set(GEOMETRY_METRICS)
            if not isinstance(value[group], dict) or set(value[group]) - permitted:
                raise ValueError("Unknown nested comparison metrics")


def check_row(table, row):
    """Validate the complete field boundary and origin of retained calculations."""
    if set(row) != FIELDS[table]:
        raise ValueError("Undeclared or missing fields in " + table)
    if "value" in row:
        if (
            table != "calculated_observations"
            or row["method"] not in CALCULATED_METHODS
        ):
            raise ValueError("Only our structural calculations may retain values")
        if row["value"] is not None and (
            isinstance(row["value"], bool)
            or not isinstance(row["value"], (int, float))
            or not math.isfinite(row["value"])
        ):
            raise ValueError("Invalid calculated scalar")
    if table == "fragment_runs":
        if row["method_commit"] != FRAGMENT_COMMIT:
            raise ValueError("Fragment method is not a verified local analysis")
        if not isinstance(row["calculated_identifiers"], dict) or (
            set(row["calculated_identifiers"]) - set(FRAGMENT_FIELDS)
        ):
            raise ValueError("Unknown computed identifier fields")
    if "analysis_metrics" in row:
        check_metrics(table, row["analysis_metrics"])
    check_tree(row)
