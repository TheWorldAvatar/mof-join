"""Read scientific content from the archived schema for external regression checks."""

QUERIES = {
    "records": """SELECT jsonb_build_array(t.source,r.content_sha256)
        FROM mofs.records r JOIN mofs.source_tables t ON t.id=r.table_id""",
    "structures": """SELECT jsonb_build_array(source_sha256)
        FROM mofs.representations""",
    "properties": """SELECT jsonb_build_array(e.source,r.content_sha256,o.property,
        o.field,o.value,o.unit,o.method,o.context_json::jsonb)
        FROM mofs.observations o JOIN mofs.entries e ON e.entity_id=o.entity_id
        LEFT JOIN mofs.records r ON r.id=o.record_id""",
}
