-- M11. For refcodes in both CoRE MOF 2019 and CoRE MOF 2025, how often does the topology agree, by the method each reports?
WITH c19 AS (SELECT DISTINCT upper(substring(e.native_key FROM '^([A-Za-z]{6}[0-9]{0,2})_')) AS refcode, t.topology
             FROM mofs_qa.topologies t JOIN mofs_qa.entries e USING (entity_id)
             WHERE t.source = 'core2019' AND e.native_key ~ '^[A-Za-z]{6}[0-9]{0,2}_'),
     c25 AS (SELECT DISTINCT upper(a.refcode) AS refcode, t.method_key, t.topology
             FROM mofs_qa.topologies t JOIN mofs_qa.entries e USING (entity_id)
             JOIN mofs.core2025_import_audit a ON split_part(a.source_key, ':', 3) = e.native_key AND a.framework_id = e.framework_id
             WHERE t.source = 'core2025' AND a.refcode IS NOT NULL),
     pairs AS (SELECT c25.method_key, refcode, bool_or(c19.topology = c25.topology) AS agree,
                      bool_and(c25.topology IN ('unnamed', 'ERROR', 'UNKNOWN', 'MISMATCH')) AS c25_unnamed
               FROM c19 JOIN c25 USING (refcode) GROUP BY 1, 2)
SELECT 'CoRE 2019 provider topology (method not stated)' AS core2019_method, method_key AS core2025_method,
       count(*) AS shared_refcodes, count(*) FILTER (WHERE agree) AS same_net,
       round(100.0 * count(*) FILTER (WHERE agree) / count(*), 1) AS agreement_pct,
       count(*) FILTER (WHERE NOT agree AND c25_unnamed) AS core2025_unnamed_only,
       round(100.0 * count(*) FILTER (WHERE agree) / nullif(count(*) FILTER (WHERE NOT c25_unnamed), 0), 1) AS agreement_pct_named_nets
FROM pairs GROUP BY method_key
