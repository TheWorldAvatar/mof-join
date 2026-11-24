-- N05. Which materials have a CrystalNets assignment that did not complete, and what does the release say about their net?
SELECT source, regexp_replace(method_key, ':ring_cutoff=.*$', '') AS method, method_complete, status,
       count(*) AS assertions, count(DISTINCT framework_id) AS materials,
       count(*) FILTER (WHERE topology IN ('unnamed', 'ERROR', 'UNKNOWN', 'MISMATCH')) AS unnamed_or_error_nets
FROM mofs_qa.topologies
GROUP BY 1, 2, 3, 4 ORDER BY 1, 2
