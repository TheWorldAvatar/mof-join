-- M22. How many hypothetical structures share an exact MOFid with a structure in another hypothetical database?
-- Hypothetical evidence is written on the ancestry counts (the rule behind origin_category) so that PostgreSQL can estimate the rows.
WITH h AS MATERIALIZED (SELECT c.value AS mofid,
                  CASE WHEN e.display_name LIKE 'tobmof-%' THEN 'ToBaCCo (MOFX-DB)'
                       WHEN e.display_name LIKE 'hMOF-%' THEN 'hMOF (MOFX-DB)'
                       ELSE c.source END AS db,
                  c.framework_id
           FROM mofs_qa.chemistry c JOIN mofs_qa.entries e USING (entity_id) JOIN mofs_qa.frameworks m ON m.framework_id = c.framework_id
           WHERE c.namespace = 'mofid' AND c.source IN ('mofxdb', 'qmof')
             AND coalesce(m.experimental_ancestry, 0) <= 0 AND m.hypothetical_ancestry > 0 AND coalesce(c.value, '') <> ''),
     g AS MATERIALIZED (SELECT mofid, count(DISTINCT db) AS dbs, count(DISTINCT framework_id) AS materials,
                  string_agg(DISTINCT db, ' + ') AS db_combo FROM h GROUP BY mofid)
SELECT coalesce(db_combo, 'TOTAL') AS databases_sharing_the_mofid,
       count(*) AS mofid_groups, sum(materials) AS hypothetical_materials
FROM g WHERE dbs > 1 GROUP BY ROLLUP (db_combo) ORDER BY 2 DESC
