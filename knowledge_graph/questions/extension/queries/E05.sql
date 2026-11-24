SELECT x.design_source, x.method, count(*) AS assignments,
       sum(CASE WHEN lower(x.topology) = lower(x.net) THEN 1 ELSE 0 END) AS same_as_design_net
FROM (SELECT DISTINCT t.claim_id, d.entity_id, d.source AS design_source, t.method_key AS method, t.topology, d.net
      FROM mofs_ext.designs d
      JOIN mofs_qa.entries e ON e.entity_id = d.entity_id
      JOIN mofs_qa.topologies t ON t.framework_id = e.framework_id
      WHERE d.net IS NOT NULL AND d.source IS NOT NULL AND t.claim_id IS NOT NULL
        AND t.topology IS NOT NULL AND t.method_key IS NOT NULL) x
GROUP BY x.design_source, x.method
