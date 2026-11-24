"""Project reported provider rows into typed subjects for release reconstruction.

These rules preserve the accepted release's field meanings. They do not discover
structural identities or replace its saved normalized property observations.
"""

from pathlib import Path

from interpretation.datasets.park.rules import procedure as park
from interpretation.normalization import doi, metals, refcode
from interpretation.normalization import reported_number as number


def as_object(payload, headers):
    """Interpret tabular cells by their headers; the original array stays intact."""
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, list) and headers:
        return dict(zip(headers, payload))
    return {}


def typed_row(dataset, event, table, seen, decisions):
    """Return a typed subject when a documented source layout is recognized."""
    row = as_object(event["payload"], table.get("headers"))
    rid = event["record_id"]
    location = table["locator"]
    if dataset == "park":
        return "park", park(row, rid, seen)
    if dataset == "synmof":
        variants = {
            "SynMOF_A.csv": "A",
            "Synmof_M_210618.csv": "M",
            "Synmof_Me_210618.csv": "Me",
        }
        variant = variants.get(location.rsplit("/", 1)[-1])
        if variant:
            filename = row.get("filename")
            return "synmof", (
                rid,
                filename,
                variant,
                refcode(filename),
                number(row.get("temperature_Celsius")),
                number(row.get("time_h")),
                number(row.get("Yield_Percent")),
                decisions.get(filename, {}).get("assessment", "source_reported"),
            )
    if dataset == "nist" and "isotherm_data" in row:
        subject = row.get("adsorbent") or {}
        return "nist_curves", (
            rid,
            row.get("filename") or event["locator"],
            subject.get("hashkey") or "unresolved:" + rid,
            subject.get("name"),
            doi(row.get("DOI")),
            row.get("category") or "unknown",
            number(row.get("temperature")),
            row.get("pressureUnits"),
            row.get("adsorptionUnits"),
            row.get("adsorbates") or [],
            len(row.get("isotherm_data") or []),
        )
    if dataset == "csd" and "has_disorder" in row:
        return "csd", (
            row.get("refcode") or Path(event["locator"]).stem,
            rid,
            row.get("formula"),
            row.get("has_disorder"),
            row.get("has_3d_structure"),
            doi((row.get("publication") or {}).get("doi")),
            row.get("synonyms") or [],
            metals(row.get("formula")),
        )
    if dataset == "bio" and location.endswith("pore_properties.csv"):
        label = "less_toxic" if "less_toxic_pore" in location else "safe"
        return "bio_labels", (
            rid,
            row.get("Refcode"),
            label,
            "provider_screening_category",
        )
    if dataset == "arc" and location == "geometric_properties.csv":
        flag = str(row.get("ARC-MOF", "")).lower()
        return "arc_membership", (
            rid,
            row.get("filename"),
            True
            if flag in {"true", "1"}
            else False
            if flag in {"false", "0"}
            else None,
            row.get("DB_num"),
        )
    return None
