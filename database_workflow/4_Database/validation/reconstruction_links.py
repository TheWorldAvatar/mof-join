"""Audit relational integrity separately from source and calculation provenance."""

OBSERVATION_AUDIT = """
SELECT count(*) AS observations,
 count(*) FILTER(WHERE o.framework_id IS NULL) AS no_framework_assignment,
 count(*) FILTER(WHERE o.framework_id IS NOT NULL AND f.framework_id IS NULL)
   AS missing_framework_target,
 count(*) FILTER(WHERE o.entity_id IS NULL) AS no_entry_pointer,
 count(*) FILTER(WHERE o.entity_id IS NOT NULL AND e.entity_id IS NULL)
   AS missing_entry_target,
 count(*) FILTER(WHERE o.representation_id IS NULL) AS no_representation_pointer,
 count(*) FILTER(WHERE o.representation_id IS NOT NULL AND s.representation_id IS NULL)
   AS missing_representation_target,
 count(*) FILTER(WHERE o.record_id IS NULL) AS no_source_record_pointer,
 count(*) FILTER(WHERE o.record_id IS NOT NULL AND r.id IS NULL)
   AS missing_source_record_target,
 count(*) FILTER(WHERE o.field='@added') AS added_field_marker,
 count(*) FILTER(WHERE o.rule_id IS NULL) AS no_named_rule,
 count(*) FILTER(WHERE o.framework_id<>s.framework_id)
   AS different_observation_and_representation_framework
FROM mofs.observations o
LEFT JOIN mofs.frameworks f USING(framework_id)
LEFT JOIN mofs.entries e USING(entity_id)
LEFT JOIN mofs.representations s USING(representation_id)
LEFT JOIN mofs.records r ON r.id=o.record_id
"""

PROVENANCE = """
SELECT split_part(entity_id,':',1) AS source, origin,property,method,field,rule_id,
 count(*) AS observations,
 count(*) FILTER(WHERE record_id IS NULL) AS without_source_record,
 count(*) FILTER(WHERE representation_id IS NULL) AS without_representation,
 count(*) FILTER(WHERE context_json::jsonb ? 'field') AS context_has_field,
 count(*) FILTER(WHERE context_json::jsonb ? 'site_export') AS context_has_site_export
FROM mofs.observations GROUP BY 1,2,3,4,5,6
"""

# These checks require targets only when an explicit pointer exists.
# Null optional pointers and unresolved external identifiers are not dangling links.
RELATIONS = [
    (
        "accepted_entry_entry",
        "mofs.accepted_entries",
        "entity_id",
        "mofs.entries",
        "entity_id",
    ),
    (
        "accepted_entry_framework",
        "mofs.accepted_entries",
        "framework_id",
        "mofs.frameworks",
        "framework_id",
    ),
    ("entry_link_entry", "mofs.entry_links", "entity_id", "mofs.entries", "entity_id"),
    (
        "entry_link_framework",
        "mofs.entry_links",
        "framework_id",
        "mofs.frameworks",
        "framework_id",
    ),
    (
        "representation_framework",
        "mofs.representations",
        "framework_id",
        "mofs.frameworks",
        "framework_id",
    ),
    (
        "representation_provenance",
        "mofs.representation_provenance",
        "representation_id",
        "mofs.representations",
        "representation_id",
    ),
    (
        "structure_file_representation",
        "mofs.structure_files",
        "representation_id",
        "mofs.representations",
        "representation_id",
    ),
    (
        "record_link_entry",
        "mofs.record_links",
        "entity_id",
        "mofs.entries",
        "entity_id",
    ),
    ("record_link_record", "mofs.record_links", "record_id", "mofs.records", "id"),
    (
        "record_link_table",
        "mofs.record_links",
        "source_table_id",
        "mofs.source_tables",
        "id",
    ),
    ("record_table", "mofs.records", "table_id", "mofs.source_tables", "id"),
    ("curve_link_curve", "mofs.curve_links", "isotherm_id", "mofs.isotherms", "id"),
    (
        "curve_link_framework",
        "mofs.curve_links",
        "framework_id",
        "mofs.frameworks",
        "framework_id",
    ),
    ("curve_record", "mofs.isotherms", "record_id", "mofs.records", "id"),
    ("point_curve", "mofs.adsorption_points", "isotherm_id", "mofs.isotherms", "id"),
    ("procedure_record", "mofs.procedures", "record_id", "mofs.records", "id"),
    (
        "procedure_link_procedure",
        "mofs.procedure_links",
        "procedure_id",
        "mofs.procedures",
        "record_id",
    ),
    (
        "procedure_link_framework",
        "mofs.procedure_links",
        "framework_id",
        "mofs.frameworks",
        "framework_id",
    ),
    (
        "chemistry_entry",
        "mofs.chemistry_assertions",
        "entity_id",
        "mofs.entries",
        "entity_id",
    ),
    (
        "chemistry_record",
        "mofs.chemistry_assertions",
        "record_id",
        "mofs.records",
        "id",
    ),
    ("label_record", "mofs.framework_labels", "record_id", "mofs.records", "id"),
    ("label_entry", "mofs.framework_labels", "entity_id", "mofs.entries", "entity_id"),
    (
        "fragment_framework",
        "mofs_recovered.fragment_runs",
        "framework_id",
        "mofs.frameworks",
        "framework_id",
    ),
    (
        "fragment_run",
        "mofs_recovered.fragment_outputs",
        "group_id",
        "mofs_recovered.fragment_runs",
        "group_id",
    ),
    (
        "pore_framework",
        "mofs_recovered.pore_observations",
        "framework_id",
        "mofs.frameworks",
        "framework_id",
    ),
    (
        "structural_left",
        "mofs.structural_relationships",
        "left_representation",
        "mofs.representations",
        "representation_id",
    ),
    (
        "structural_right",
        "mofs.structural_relationships",
        "right_representation",
        "mofs.representations",
        "representation_id",
    ),
    (
        "assertion_left",
        "mofs_links.assertions",
        "left_representation",
        "mofs.representations",
        "representation_id",
    ),
    (
        "assertion_right",
        "mofs_links.assertions",
        "right_representation",
        "mofs.representations",
        "representation_id",
    ),
    (
        "reported_base_record",
        "mofs_reported.rows",
        "base_record_id",
        "mofs.records",
        "id",
    ),
    (
        "reported_table",
        "mofs_reported.rows",
        "table_id",
        "mofs_reported.tables",
        "table_id",
    ),
    (
        "park_reported_row",
        "mofs_reported.park",
        "row_id",
        "mofs_reported.rows_park",
        "row_id",
    ),
    (
        "nist_reported_row",
        "mofs_reported.nist_curves",
        "row_id",
        "mofs_reported.rows_nist",
        "row_id",
    ),
    (
        "synmof_reported_row",
        "mofs_reported.synmof",
        "row_id",
        "mofs_reported.rows_synmof",
        "row_id",
    ),
]


def missing_query(left, key, right, target):
    """Return missing explicit destinations, not rows with no asserted link."""
    return (
        f"SELECT count(*) AS missing FROM {left} l WHERE l.{key} IS NOT NULL "
        f"AND NOT EXISTS (SELECT 1 FROM {right} r WHERE r.{target}=l.{key})"
    )
