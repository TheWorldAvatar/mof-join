-- P08. Which MOFs have the same topology as ZIF-8?
WITH z AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias = 'zif-8'),
     t AS (SELECT framework_id, source, regexp_replace(method_key, ':ring_cutoff=.*$', '') AS method, topology
           FROM mofs_qa.topologies),
     zn AS (SELECT DISTINCT source, method, topology FROM t JOIN z USING (framework_id))
SELECT t.source, t.method, t.topology AS zif8_net,
       count(DISTINCT t.framework_id) FILTER (WHERE t.framework_id NOT IN (SELECT framework_id FROM z)) AS other_materials_same_net,
       (array_agg(DISTINCT e.native_key) FILTER (WHERE t.framework_id NOT IN (SELECT framework_id FROM z)))[1:8] AS examples
FROM t JOIN zn USING (source, method, topology)
LEFT JOIN LATERAL (SELECT native_key FROM mofs_qa.entries e WHERE e.framework_id = t.framework_id AND e.source = t.source LIMIT 1) e ON true
GROUP BY 1, 2, 3 ORDER BY 1, 2
