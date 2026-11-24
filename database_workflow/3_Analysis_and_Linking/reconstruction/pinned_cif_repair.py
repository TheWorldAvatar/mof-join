"""Pinned syntax-only CIF repairs; coordinates and chemistry remain unchanged."""

import re

import gemmi

PATTERN = re.compile(
    (
        "(?m)^([ \\t]*_(?:symmetry_space_group_name_H-M|space_gro"
        "up_name_H-M_alt)[ \\t]+)([^\\r\\n]+)$"
    )
)


def repair(data):
    """Apply syntax-only quoting repairs without changing atomic coordinates."""
    original = data.decode("utf-8-sig")
    changes = []

    def change(m):
        value = m.group(2).strip()
        if value.startswith(("'", '"')) or "#" in value or len(value.split()) < 2:
            return m.group(0)
        try:
            group = gemmi.find_spacegroup_by_name(value)
        except Exception:
            return m.group(0)
        if group is None:
            return m.group(0)
        changes.append(value)
        return m.group(1) + gemmi.cif.quote(value)

    updated = PATTERN.sub(change, original)

    def audit_change(m):
        value = m.group(2).strip()
        if value.startswith(("'", '"', ";")) or "#" in value or len(value.split()) < 2:
            return m.group(0)
        changes.append("quote_audit_creation_method:" + value)
        return m.group(1) + gemmi.cif.quote(value)

    updated = re.sub(
        "(?m)^([ \\t]*_audit_creation_method[ \\t]+)([^\\r\\n]+)$",
        audit_change,
        updated,
    )
    if re.search("(?m)^_end[ \\t]*\\s*\\Z", updated):
        updated = re.sub("(?m)^_end[ \\t]*\\s*\\Z", "", updated)
        changes.append("remove_trailing_nonstandard_end_marker")
    return (updated.encode(), changes) if changes else (None, [])
