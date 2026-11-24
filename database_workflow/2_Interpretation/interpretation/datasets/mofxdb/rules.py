"""Interpret MOFX-DB parent collections without conflating database identifiers."""

from interpretation.claims import label, relation

VERSION = "5"
PARENTS = {
    "CoREMOF 2019": "core2019",
    "CoREMOF 2014": "core2014",
    "BoydWoo": "boyd",
    "Boyd-Woo": "boyd",
    "QMOF": "qmof",
}


def interpret_fields(output, fields, table):
    """Retain provider version, original name and textural-calculation context."""
    parent = fields.get("database")
    if isinstance(parent, dict):
        parent = parent.get("name")
    label(output, fields, "database", "parent_collection")
    label(output, fields, "mofdb_version", "provider_version")
    return


def enrich(output, fields, table):
    """Propose an original structure within its declared parent collection."""
    parent = fields.get("database")
    if isinstance(parent, dict):
        parent = parent.get("name")
    if parent and fields.get("name"):
        relation(
            output,
            "reported_source_structure",
            dict(
                dataset=PARENTS.get(parent), scheme="source_name", value=fields["name"]
            ),
            "name",
            fields["name"],
            parent_collection=parent,
            parent_version="unspecified",
            parent_mapping_known=parent in PARENTS,
        )
