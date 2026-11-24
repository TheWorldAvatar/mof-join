"""Dispatch checks requiring coordinate evidence supplied by the analysis stage."""

from copy import deepcopy

from interpretation.registry import SOURCES


def resolve(row, geometry):
    """Apply a dataset's geometry hook, or preserve its existing observations."""
    source = SOURCES.get(row.get("dataset"))
    checker = getattr(source, "resolve_geometry", None)
    if checker is not None:
        return checker(row, geometry)
    return deepcopy(row.get("observations", []))
