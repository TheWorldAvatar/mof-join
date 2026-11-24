-- M18. In the Boyd–Woo database, which functional groups raise CO₂ uptake (0.15 bar, 298 K) compared with the unfunctionalised parent, by the median ratio per group?
-- The functional groups and the entry name are read from mofs_ext.designs (the Boyd-Woo file's functional_groups
-- column, as the graph gives it) instead of from the raw source records.
WITH b AS (SELECT d.native_key, a.value AS uptake, coalesce(d.functional_groups, '') AS fg,
                  substring(d.native_key FROM '^(str_m[0-9]+_o[0-9]+_o[0-9]+_[a-z0-9]+)_sym') AS parent_key
           FROM mofs_qa.adsorption_cache a
           JOIN mofs_ext.designs d ON d.entity_id = a.entity_id
           WHERE a.benchmark_scenario = 'boyd_CO2_015bar_298K_default' AND a.unit = 'mmol/g'),
     parent AS (SELECT parent_key, avg(uptake) AS parent_uptake, count(*) AS n_parent FROM b
                WHERE fg = '' GROUP BY parent_key),
     ratio AS (SELECT b.fg, b.uptake / p.parent_uptake AS r FROM b JOIN parent p USING (parent_key)
               WHERE b.fg <> '' AND p.parent_uptake > 0)
SELECT fg AS functional_group, count(*) AS variants_with_parent,
       round((percentile_cont(0.5) WITHIN GROUP (ORDER BY r))::numeric, 3) AS median_ratio_to_parent,
       round(100.0 * avg((r > 1)::int), 1) AS pct_variants_above_parent
FROM ratio WHERE fg NOT LIKE '%-%'
GROUP BY fg ORDER BY median_ratio_to_parent DESC
