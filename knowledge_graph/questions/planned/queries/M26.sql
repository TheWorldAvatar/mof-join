-- M26. What net does each database give for the Boyd–Woo str_m5_o16_o16_sra_sym.77?
WITH e AS (SELECT entity_id, framework_id, native_key FROM mofs_qa.entries WHERE source = 'boyd' AND native_key = 'str_m5_o16_o16_sra_sym.77')
SELECT 'Boyd name (design net)' AS method, substring(native_key FROM '^str_m[0-9]+_o[0-9]+_o[0-9]+_([a-z0-9]+)_sym') AS net FROM e
UNION ALL
SELECT 'Boyd source column "topology" (generator input)', r.payload_json::jsonb ->> 41
FROM e JOIN mofs_qa.adsorption_cache a ON a.entity_id = e.entity_id AND a.framework_id = e.framework_id
JOIN mofs.records r ON r.id = a.record_id
GROUP BY 1, 2
UNION ALL
SELECT 'topology assertion: ' || t.source || ' / ' || t.method_key, t.topology
FROM mofs_qa.topologies t WHERE t.framework_id IN (SELECT framework_id FROM e)
