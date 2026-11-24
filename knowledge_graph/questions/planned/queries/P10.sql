-- P10. How many hypothetical MOFs have the same topology as MIL-53?
WITH t AS (SELECT framework_id, source, topology,
                  CASE WHEN method_key ILIKE '%mofid%' THEN 'MOFid topology (QMOF, MOFX-DB)'
                       WHEN source = 'core2025' THEN 'CrystalNets single-node (CoRE MOF 2025)'
                       WHEN source = 'arc' THEN 'ARC-MOF likely topology'
                       ELSE 'CoRE MOF 2019 provider topology' END AS method
           FROM mofs_qa.topologies
           UNION ALL
           SELECT framework_id, 'boyd', substring(native_key FROM '^str_m[0-9]+_o[0-9]+_o[0-9]+_([a-z0-9]+)_sym'),
                  'Boyd-Woo design net (from name)'
           FROM mofs_qa.entries WHERE source = 'boyd'),
     mil AS (SELECT DISTINCT method, topology FROM t
             WHERE framework_id IN (SELECT framework_id FROM mofs_qa.names WHERE alias = 'mil-53')
               AND topology NOT IN ('unnamed', 'ERROR', 'UNKNOWN', 'MISMATCH'))
SELECT mil.method, mil.topology AS mil53_net,
       count(DISTINCT t.framework_id) AS hypothetical_materials_same_net,
       string_agg(DISTINCT t.source, ', ') AS hypothetical_sources
FROM mil
LEFT JOIN t ON t.method = mil.method AND t.topology = mil.topology
           AND t.framework_id IN (SELECT framework_id FROM mofs_qa.frameworks WHERE hypothetical_evidence)
GROUP BY 1, 2 ORDER BY 1, 2
