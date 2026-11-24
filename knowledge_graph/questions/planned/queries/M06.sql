-- M06. Which MOFs flagged as possibly biocompatible have a measured water-stability label, and which of them are water-stable?
WITH bio AS (SELECT DISTINCT e.framework_id, e.native_key, split_part(st.locator, '/', 2) AS bio_table
             FROM mofs_qa.entries e
             JOIN mofs.record_links rl ON rl.entity_id = e.entity_id
             JOIN mofs.records r ON r.id = rl.record_id
             JOIN mofs.source_tables st ON st.id = r.table_id
             WHERE e.source = 'bio'),
     ws AS (SELECT framework_id, min(value) AS lo, max(value) AS hi, count(*) AS n FROM mofs_qa.observations
            WHERE property = 'water_stability_ordinal' AND source = 'ws24' GROUP BY framework_id)
SELECT bio.bio_table, count(DISTINCT bio.framework_id) AS bio_materials,
       count(DISTINCT bio.framework_id) FILTER (WHERE ws.framework_id IS NOT NULL) AS with_ws24_label,
       count(DISTINCT bio.framework_id) FILTER (WHERE ws.lo >= 3) AS ws24_water_stable,
       count(DISTINCT bio.framework_id) FILTER (WHERE ws.hi <= 2) AS ws24_unstable,
       count(DISTINCT bio.framework_id) FILTER (WHERE ws.lo < 3 AND ws.hi >= 3) AS ws24_conflicting,
       string_agg(DISTINCT bio.native_key, ', ') FILTER (WHERE ws.lo >= 3) AS stable_refcodes
FROM bio LEFT JOIN ws USING (framework_id)
GROUP BY ROLLUP (bio.bio_table) ORDER BY 1
