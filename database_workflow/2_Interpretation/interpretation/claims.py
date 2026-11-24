"""Build traceable source claims without assigning material identity."""

import re

from interpretation.common import identifier, lookup, number, quantity


def present(value):
    """Recognize missing labels without dropping numeric zero or false flags."""
    return value is not None and str(value).strip().casefold() not in {
        "",
        "nan",
        "none",
        "null",
        "unknown",
        "n/a",
        "-",
    }


def mark(output, fields, path):
    """Record exact field coverage; nested objects remain partially interpreted."""
    key = path if path in fields else path.split(".")[0]
    bucket = "recognized_fields" if key == path else "partially_interpreted_fields"
    if key not in output[bucket]:
        output[bucket].append(key)


def label(output, fields, path, meaning, method="provider_reported", **context):
    """Retain a categorical claim, its provider spelling and its method."""
    raw = lookup(fields, path)
    if not present(raw):
        return
    mark(output, fields, path)
    output.setdefault("labels", []).append(
        dict(
            property=meaning,
            value=raw,
            raw_value=raw,
            field=path,
            method=method,
            context=context,
            status="reported",
        )
    )


def relation(output, relation_type, target, field, raw, **context):
    """Describe a directed source claim; its target is never an identity alias."""
    output["relationships"].append(
        dict(
            relation=relation_type,
            target=target,
            field=field,
            raw_value=raw,
            context=context,
            status="candidate",
            automatic_merge=False,
            property_transfer=False,
        )
    )


def reference(
    output, value, field, dataset, relation_type="reported_source_structure", **context
):
    """Nominate a source-scoped parent without transferring its identifiers."""
    if present(value):
        relation(
            output,
            relation_type,
            dict(
                dataset=dataset,
                scheme="source_name",
                value=str(value).removesuffix(".cif"),
            ),
            field,
            value,
            **context,
        )


def scalar(
    output,
    fields,
    path,
    property_name,
    unit,
    context=None,
    conversion=(1, 0),
    raw_unit=None,
    nonnegative=False,
):
    """Interpret a declared scalar, preserving unresolved and out-of-range values."""
    raw = lookup(fields, path)
    if raw is None:
        return None
    mark(output, fields, path)
    obs = quantity(
        property_name,
        raw,
        raw_unit or unit,
        unit,
        conversion,
        path,
        context or {"subject": "source_structure_record"},
    )
    if nonnegative and obs["value"] is not None and obs["value"] < 0:
        obs.update(value=None, status="invalid_range")
    output["observations"].append(obs)
    return obs


def identifiers(output, fields, paths):
    """Read explicit additional identifier fields without interpreting prose."""
    for path, scheme in paths.items():
        raw = lookup(fields, path)
        if not present(raw):
            continue
        mark(output, fields, path)
        for value in raw if isinstance(raw, list) else [raw]:
            if not isinstance(value, (str, int)) or isinstance(value, bool):
                continue
            if scheme in {"ccdc_deposition", "cod_deposition"}:
                tokens = re.findall(r"(?<![\w.])\d{5,8}(?![\w.])", str(value))
            else:
                tokens = [str(value)]
            for token in tokens:
                claim = identifier(scheme, token, path, "candidate")
                claim["raw_value"] = value
                output["identifiers"].append(claim)


def publication_text(output, text, field):
    """Recognize explicitly marked deposits/refcodes and DOI strings in source text.

    Bare integers, product numbers and six-letter prose are not identifiers.
    Extracted claims still require external resolution and product assignment.
    """
    if not isinstance(text, str):
        return
    patterns = {
        "ccdc_deposition": r"\bCCDC\s*(?:No\.?\s*)?[:#]?\s*(\d{5,8})\b",
        "cod_deposition": r"\bCOD\s*(?:No\.?\s*)?[:#]?\s*(\d{7})\b",
        "csd_refcode": r"\brefcode\s*[:#]?\s*([A-Z]{6}(?:\d{2})?)\b",
        "doi": r"\b(10\.\d{4,9}/[^\s<>\"]+)",
    }
    for scheme, pattern in patterns.items():
        for match in re.finditer(
            pattern, text, flags=0 if scheme == "csd_refcode" else re.I
        ):
            value = match[1].rstrip(".,;")
            claim = identifier(
                scheme,
                value,
                field,
                "candidate",
                "publication" if scheme == "doi" else "record",
            )
            claim.update(raw_value=text, evidence_span=[match.start(1), match.end(1)])
            output["identifiers"].append(claim)


def close(a, b, tolerance=0.01):
    """Compare finite positive quantities at a declared relative tolerance."""
    a, b = number(a), number(b)
    return (
        a is not None and b is not None and b > 0 and abs(a - b) <= tolerance * abs(b)
    )
