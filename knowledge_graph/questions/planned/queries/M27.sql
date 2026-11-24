-- M27. How many refcode families get a different net from MOFid than from CrystalNets all-node?
WITH fam AS MATERIALIZED (SELECT DISTINCT entity_id, upper(left(value, 6)) AS f FROM mofs_qa.chemistry
             WHERE namespace = 'csd_refcode' AND source = 'qmof' AND value ~* '^[A-Z]{6}'),
     mofid AS MATERIALIZED (SELECT fam.f, t.topology FROM mofs_qa.topologies t JOIN fam USING (entity_id)
               WHERE t.method_key = 'qmof:topology:provider:info.mofid.topology'
                 AND t.topology NOT IN ('ERROR', 'UNKNOWN', 'MISMATCH', 'unnamed')),
     cn AS MATERIALIZED (SELECT upper(left(a.refcode, 6)) AS f, t.topology, t.method_key
            FROM mofs_qa.topologies t JOIN mofs_qa.entries e USING (entity_id)
            JOIN mofs.core2025_import_audit a ON split_part(a.source_key, ':', 3) = e.native_key AND a.framework_id = e.framework_id
            WHERE t.source = 'core2025' AND a.refcode IS NOT NULL
              AND t.topology NOT IN ('ERROR', 'UNKNOWN', 'MISMATCH', 'unnamed')),
     fams AS (SELECT cn.method_key, f, bool_or(mofid.topology = cn.topology) AS any_same
              FROM mofid JOIN cn USING (f) GROUP BY 1, 2)
SELECT 'QMOF MOFid net' AS method_a, method_key AS method_b,
       count(*) AS families_with_both, count(*) FILTER (WHERE NOT any_same) AS families_different_net,
       round(100.0 * count(*) FILTER (WHERE NOT any_same) / count(*), 1) AS pct_different
FROM fams GROUP BY method_key
