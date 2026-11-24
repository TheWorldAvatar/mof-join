-- L13. What water-stability label does WS24 give ZIF-8, and was acid or base stability tested?
SELECT e.native_key, o.method, o.value AS water_label, st.locator AS source_table,
       (SELECT jsonb_object_agg(h.k, p.v)
          FROM jsonb_array_elements_text(st.headers_json::jsonb) WITH ORDINALITY h(k, i)
          JOIN jsonb_array_elements_text(r.payload_json::jsonb) WITH ORDINALITY p(v, j) ON h.i = p.j
         WHERE h.k IN ('acid', 'base', 'boiling', 'confidence', 'stability_label', 'refcode', 'DOI')) AS stored_fields
FROM mofs_qa.observations o
JOIN mofs_qa.entries e ON e.entity_id = o.entity_id
LEFT JOIN mofs.records r ON r.id = o.record_id
LEFT JOIN mofs.source_tables st ON st.id = r.table_id
WHERE o.source = 'ws24' AND o.property = 'water_stability_ordinal'
  AND o.framework_id = ANY (ARRAY(SELECT framework_id FROM mofs_qa.names WHERE alias = 'zif-8'))
