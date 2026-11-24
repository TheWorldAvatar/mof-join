"""Apply explicit YAML field definitions without guessing names, meanings or units."""

import re
from pathlib import Path

import yaml

from interpretation.claims import label, mark, relation
from interpretation.common import (
    file_hash,
    identifier,
    lookup,
    number,
    quantity,
    result,
)

DATASETS = Path(__file__).resolve().parent / "datasets"
EMPTY = {"", "-", "n/a", "none", "nan", "unknown"}


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate mapping keys instead of silently replacing definitions."""


def unique_mapping(loader, node, deep=False):
    """Construct an ordinary dictionary with unambiguous keys."""
    output = {}
    for key, value in node.value:
        key = loader.construct_object(key, deep=deep)
        if key in output:
            raise ValueError(f"Duplicate field-mapping key: {key}")
        output[key] = loader.construct_object(value, deep=deep)
    return output


UniqueLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping
)


def validate(document):
    """Reject incomplete definitions and undeclared unit conversions."""
    allowed = {
        "schema_version",
        "dataset",
        "version",
        "record_type",
        "identifiers",
        "properties",
        "labels",
        "structures",
    }
    if not isinstance(document, dict) or set(document) - allowed:
        raise ValueError("Invalid mapping document or unknown settings")
    if document.get("schema_version") != 1 or not isinstance(
        document.get("dataset"), str
    ):
        raise ValueError("Mapping needs schema_version: 1 and a dataset ID")
    if not re.fullmatch(r"[a-z][a-z0-9_]*", document["dataset"]):
        raise ValueError("Invalid mapping dataset ID")
    if not isinstance(document.get("version"), (int, str)) or isinstance(
        document["version"], bool
    ):
        raise ValueError("Mapping needs an explicit version")
    if not isinstance(document.get("record_type", "source_record"), str):
        raise ValueError("record_type must be a string")
    keys = {"field", "when", "context", "context_fields", "include_table", "method"}
    extra = {
        "identifiers": {"scheme", "normalize", "scope", "status"},
        "properties": {
            "property",
            "unit",
            "source_unit",
            "factor",
            "offset",
            "minimum",
            "maximum",
            "unit_basis",
        },
        "labels": {"property"},
        "structures": set(),
    }
    for section, additions in extra.items():
        rows = document.get(section, [])
        if not isinstance(rows, list):
            raise ValueError(f"{section} must be a list")
        for row in rows:
            if not isinstance(row, dict) or set(row) - keys - additions:
                raise ValueError(f"Unknown settings in {section}")
            if not isinstance(row.get("field"), str) or not row["field"]:
                raise ValueError("Every mapping requires a field")
            required = {
                "identifiers": ["scheme"],
                "properties": ["property", "unit"],
                "labels": ["property"],
                "structures": [],
            }[section]
            if any(not isinstance(row.get(k), str) or not row[k] for k in required):
                raise ValueError(f"Missing required meaning in {section}")
            normalizer = row.get("normalize", "none")
            if normalizer not in {"none", "cif_suffix", "refcode_prefix"}:
                raise ValueError("Unknown identifier normalizer")
            when = row.get("when", {})
            if (
                not isinstance(when, dict)
                or set(when) - {"locator", "not_locator", "locator_suffix", "role"}
                or any(not isinstance(v, str) for v in when.values())
            ):
                raise ValueError("Invalid table selector")
            for key in ("context", "context_fields"):
                if not isinstance(row.get(key, {}), dict):
                    raise ValueError(f"{key} must be a mapping")
            if any(
                not isinstance(v, str) for v in row.get("context_fields", {}).values()
            ):
                raise ValueError("context_fields must contain source field paths")
            if section == "properties":
                raw_unit = row.get("source_unit", row["unit"])
                if not isinstance(raw_unit, str) or not raw_unit:
                    raise ValueError("source_unit must be explicit")
                if raw_unit != row["unit"] and not {"factor", "offset"} <= row.keys():
                    raise ValueError(
                        "Different units require an explicit factor and offset"
                    )
                for key in ("factor", "offset", "minimum", "maximum"):
                    if key in row and number(row[key]) is None:
                        raise ValueError(f"{key} must be a finite number")
                if number(row.get("factor", 1)) == 0:
                    raise ValueError("A unit conversion cannot have a zero factor")
                if (
                    "minimum" in row
                    and "maximum" in row
                    and number(row["minimum"]) > number(row["maximum"])
                ):
                    raise ValueError("Invalid property bounds")
    return document


def matches(rule, table):
    """Apply exact table selectors, keeping similarly named tables separate."""
    when = rule.get("when", {})
    locator = table.get("locator", "")
    return (
        all(table.get(k) == v for k, v in when.items() if k in {"role", "locator"})
        and ("not_locator" not in when or locator != when["not_locator"])
        and ("locator_suffix" not in when or locator.endswith(when["locator_suffix"]))
    )


def context_for(rule, fields, table):
    """Retain source context without borrowing conditions from other records."""
    context = dict(rule.get("context", {}))
    for key, path in rule.get("context_fields", {}).items():
        context[key] = lookup(fields, path)
    if rule.get("include_table"):
        context["table"] = table["locator"]
    return context


class FieldMapping:
    """Read a dataset's required meanings from a small, versioned YAML file."""

    def __init__(self, path):
        """Load and validate definitions once; remember the exact bytes used."""
        self.path = Path(path).resolve()
        before = file_hash(self.path)
        self.document = validate(yaml.load(self.path.read_text(), Loader=UniqueLoader))
        if file_hash(self.path) != before:
            raise ValueError("Field mapping changed while loading")
        self.sha256 = before
        self.dataset = self.document["dataset"]
        self.version = str(self.document["version"])

    def interpret(self, fields, table):
        """Produce typed field values; all unspecified fields remain unmapped."""
        output = result(self.document.get("record_type", "source_record"))
        for section in ("identifiers", "properties", "labels", "structures"):
            for rule in self.document.get(section, []):
                field = rule["field"]
                raw = lookup(fields, field)
                if raw is None or not matches(rule, table):
                    continue
                mark(output, fields, field)
                if section == "identifiers":
                    self.add_identifier(output, rule, raw)
                elif section == "properties":
                    self.add_property(output, rule, raw, fields, table)
                elif section == "labels":
                    label(
                        output,
                        fields,
                        field,
                        rule["property"],
                        rule.get("method", "provider_reported"),
                        **context_for(rule, fields, table),
                    )
                elif isinstance(raw, str) and raw.lower().endswith(".cif"):
                    name = raw.replace("\\", "/").rsplit("/", 1)[-1][:-4]
                    relation(
                        output,
                        "has_structure_file",
                        dict(dataset=self.dataset, scheme="source_name", value=name),
                        field,
                        raw,
                        association="source_reported",
                        coordinates_checked=False,
                    )
                else:
                    output["issues"].append("unresolved_structure_reference:" + field)
        return output

    @staticmethod
    def add_identifier(output, rule, raw):
        """Apply only the normalizer explicitly selected for this field."""
        for value in raw if isinstance(raw, list) else [raw]:
            if not isinstance(value, (str, int)) or isinstance(value, bool):
                continue
            text = str(value).strip()
            if text.casefold() in EMPTY:
                continue
            if rule.get("normalize") == "refcode_prefix":
                match = re.match(r"^([A-Z]{6}(?:\d{2})?)(?=$|[_ .])", text)
                if not match:
                    output["issues"].append("unresolved_refcode:" + rule["field"])
                    continue
                text = match[1]
            elif rule.get("normalize") == "cif_suffix":
                text = text.removesuffix(".cif")
            claim = identifier(
                rule["scheme"],
                text,
                rule["field"],
                rule.get("status", "candidate"),
                rule.get("scope", "record"),
            )
            claim["raw_value"] = value
            output["identifiers"].append(claim)

    @staticmethod
    def add_property(output, rule, raw, fields, table):
        """Convert declared units and enforce bounds even with enrichment disabled."""
        unit = rule["unit"]
        conversion = (number(rule.get("factor", 1)), number(rule.get("offset", 0)))
        observation = quantity(
            rule["property"],
            raw,
            rule.get("source_unit", unit),
            unit,
            conversion,
            rule["field"],
            context_for(rule, fields, table),
        )
        value = observation["value"]
        if value is not None and (
            ("minimum" in rule and value < number(rule["minimum"]))
            or ("maximum" in rule and value > number(rule["maximum"]))
        ):
            observation.update(value=None, status="invalid_range")
        observation["unit_basis"] = rule.get("unit_basis", "explicit_field_mapping")
        output["observations"].append(observation)
