-- P09. What linker SMILES are recorded for HKUST-1?
WITH h AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('hkust-1', 'hkust1', 'cu-btc', 'cubtc', 'mof-199', 'cu3(btc)2'))
SELECT c.source, c.namespace, coalesce(c.method, '') AS method, c.value AS smiles,
       count(*) AS claims, count(DISTINCT c.framework_id) AS materials,
       bool_and(c.parses) AS parses, bool_and(c.sanitizes) AS sanitizes
FROM mofs_qa.chemistry c JOIN h USING (framework_id)
WHERE c.namespace IN ('smiles:linkers', 'smiles:unassigned')
GROUP BY 1, 2, 3, 4 ORDER BY 1, 2, claims DESC
