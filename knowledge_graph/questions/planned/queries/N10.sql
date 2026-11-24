-- N10. For hypothetical structures designed on the pcu net, which node and linker specification was used for str_m3_o2_o8_pcu?
WITH e AS (SELECT entity_id, framework_id, native_key FROM mofs_qa.entries
           WHERE source = 'boyd' AND native_key LIKE 'str\_m3\_o2\_o8\_pcu\_sym.%')
SELECT DISTINCT e.native_key, r.payload_json::jsonb ->> 38 AS metal_node_id, r.payload_json::jsonb ->> 39 AS organic_linker1_id,
       r.payload_json::jsonb ->> 40 AS organic_linker2_id, r.payload_json::jsonb ->> 41 AS design_topology,
       r.payload_json::jsonb ->> 37 AS functional_groups
FROM e JOIN mofs_qa.adsorption_cache a ON a.entity_id = e.entity_id AND a.framework_id = e.framework_id
JOIN mofs.records r ON r.id = a.record_id
WHERE coalesce(r.payload_json::jsonb ->> 37, '') = ''
