"""Shared representations and checks for source interpretation results."""

import hashlib
import json
import math
from collections import Counter


def canonical(value):
    """Serialize values using the extraction event format's JSON convention."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def file_hash(path):
    """Return a file's SHA-256 without loading its complete contents into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024**2), b""):
            digest.update(block)
    return digest.hexdigest()


def number(value):
    """Return a finite scalar number, rejecting booleans, ranges and missing values."""
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def decode(payload, headers):
    """Return unambiguous named fields and identify columns that need interpretation.

    Duplicate or unnamed columns are not collapsed into one dictionary value.
    Their positions are reported explicitly; their contents remain in the
    referenced extraction record. Object records retain their keys unchanged.
    """
    if headers is None:
        if isinstance(payload, dict):
            return payload, list(payload), []
        return {}, ["@payload"], ["record_is_not_an_object"]
    if not isinstance(payload, list):
        raise ValueError("Expected an array record for table headers")
    counts = Counter(headers)
    fields, available, issues = {}, [], []
    for index, value in enumerate(payload):
        name = headers[index] if index < len(headers) else None
        if not name or counts[name] != 1:
            available.append(f"@column_{index}:{name or ''}")
            if name:
                issues.append(f"ambiguous_column:{name}")
        else:
            fields[name] = value
            available.append(name)
    if len(payload) != len(headers):
        issues.append("row_width_mismatch")
    return fields, available, sorted(set(issues))


def result(record_type="unclassified"):
    """Create an empty, common result for a dataset-specific interpreter."""
    return dict(
        record_type=record_type,
        identifiers=[],
        observations=[],
        relationships=[],
        labels=[],
        recognized_fields=[],
        partially_interpreted_fields=[],
        issues=[],
    )


def identifier(scheme, value, field, status="reported", scope="record"):
    """Describe an identifier claim without validating its external target."""
    return dict(
        scheme=scheme,
        value=str(value).strip(),
        raw_value=value,
        field=field,
        status=status,
        scope=scope,
    )


def quantity(property_name, raw_value, raw_unit, unit, conversion, field, context):
    """Apply an explicit conversion and retain raw values and unresolved outcomes.

    The source rule supplies (factor, offset) or None when the unit is unresolved.
    This function does not infer units or declare the resulting value accepted.
    """
    value = number(raw_value)
    status = "interpreted"
    if value is None:
        status = "missing_or_non_numeric"
    elif conversion is None:
        value = None
        status = "unresolved_unit"
    else:
        factor, offset = conversion
        value = value * factor + offset
        if not math.isfinite(value):
            value = None
            status = "invalid_value"
    return dict(
        property=property_name,
        raw_value=raw_value,
        raw_unit=raw_unit,
        value=value,
        unit=unit if conversion is not None else None,
        status=status,
        field=field,
        context=context,
    )


def lookup(fields, path):
    """Read a literal column name first, then a nested JSON dictionary path."""
    if path in fields:
        return fields[path]
    value = fields
    for part in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value
