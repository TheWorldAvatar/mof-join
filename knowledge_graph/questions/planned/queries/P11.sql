-- P11. How many experimental MOFs have pcu topology?
WITH t AS (SELECT t.framework_id, t.source, regexp_replace(t.method_key, ':ring_cutoff=.*$', '') AS method
           FROM mofs_qa.topologies t JOIN mofs_qa.frameworks m USING (framework_id)
           WHERE m.experimental_evidence AND t.topology = 'pcu')
SELECT coalesce(source, 'ANY SOURCE/METHOD (distinct)') AS source, coalesce(method, '') AS method,
       count(DISTINCT framework_id) AS experimental_pcu_materials
FROM t GROUP BY GROUPING SETS ((source, method), ()) ORDER BY (source IS NULL), 1, 2
