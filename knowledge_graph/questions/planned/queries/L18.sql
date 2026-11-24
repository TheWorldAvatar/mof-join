-- L18. Does CoRE MOF 2019 record open metal sites for HKUST-1?
WITH h AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('hkust-1', 'hkust1', 'cu-btc', 'cubtc', 'mof-199', 'cu3(btc)2')),
     s AS (SELECT e.native_key,
                  string_agg(DISTINCT c.value, ',') FILTER (WHERE c.namespace = 'annotation:Has_OMS') AS has_oms,
                  string_agg(DISTINCT c.value, ',') FILTER (WHERE c.namespace = 'annotation:Open_Metal_Sites') AS oms_metals
           FROM mofs_qa.chemistry c JOIN h USING (framework_id) JOIN mofs_qa.entries e ON e.entity_id = c.entity_id
           WHERE c.source = 'core2019' AND c.namespace IN ('annotation:Has_OMS', 'annotation:Open_Metal_Sites')
           GROUP BY e.native_key)
SELECT has_oms, coalesce(oms_metals, '') AS open_metal_sites, count(*) AS core2019_structures,
       (array_agg(native_key ORDER BY native_key))[1:6] AS examples
FROM s GROUP BY 1, 2 ORDER BY 3 DESC
