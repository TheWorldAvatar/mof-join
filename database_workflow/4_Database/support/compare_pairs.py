"""Resolve PostgreSQL model IDs for the independent pair-comparison tool."""

from geometry.compare_pairs import compare_pairs as compare


def read_model(value, connection):
    """Read a representation without changing coordinates or quality labels."""
    escaped = value.replace("'", "''")
    rows = connection.rows(
        (
            "select coordinate_payload,quality,hydrogen_policy from "
            "mofs.representations where representation_id='"
        )
        + escaped
        + "'"
    )
    if not rows:
        raise ValueError(f"No CIF or retained representation: {value}")
    row = rows[0]
    raw = row["coordinate_payload"]
    if not raw.startswith("\\x"):
        raise ValueError("Expected hexadecimal PostgreSQL bytea output")
    return bytes.fromhex(raw[2:]), {
        "representation_id": value,
        "quality": row["quality"],
        "hydrogen_policy": row["hydrogen_policy"],
    }


def compare_pairs(pairs, connection, output, timeout):
    """Compare pairs using source CIFs or a read-only PostgreSQL lookup."""
    return compare(pairs, output, timeout, lambda value: read_model(value, connection))
