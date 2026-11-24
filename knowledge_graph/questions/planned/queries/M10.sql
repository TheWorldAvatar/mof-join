-- M10. For ZIF-8 and HKUST-1, what net does each method give (CrystalNets all-node, MOFid)?
WITH m AS (SELECT DISTINCT 'ZIF-8' AS mof, framework_id FROM mofs_qa.names WHERE alias = 'zif-8'
           UNION SELECT DISTINCT 'HKUST-1', framework_id FROM mofs_qa.names WHERE alias IN ('hkust-1', 'hkust1', 'cu-btc', 'cubtc', 'mof-199', 'cu3(btc)2'))
SELECT m.mof, t.source, regexp_replace(t.method_key, ':ring_cutoff=.*$', '') AS method,
       string_agg(DISTINCT t.topology, ', ') AS nets, count(*) AS assertions,
       CASE WHEN t.method_key ILIKE '%mofid%' THEN 'MOFid'
            WHEN t.method_key ILIKE '%crystalnets%' OR t.method_key ILIKE '%SingleNodes%' THEN 'CrystalNets single-node'
            ELSE 'provider (method not stated)' END AS method_family
FROM mofs_qa.topologies t JOIN m USING (framework_id)
GROUP BY 1, 2, 3, 6 ORDER BY 1, 2, 3
