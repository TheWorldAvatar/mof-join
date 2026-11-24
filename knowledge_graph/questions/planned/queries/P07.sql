-- P07. What topology is recorded for ZIF-8?
WITH z AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias = 'zif-8')
SELECT t.source, regexp_replace(t.method_key, ':ring_cutoff=.*$', '') AS method,
       t.topology, count(*) AS assertions, count(DISTINCT t.framework_id) AS materials,
       string_agg(DISTINCT t.status, ',') AS status, bool_or(t.method_complete) AS any_method_complete
FROM mofs_qa.topologies t JOIN z USING (framework_id)
GROUP BY 1, 2, 3 ORDER BY 1, 2, 3
