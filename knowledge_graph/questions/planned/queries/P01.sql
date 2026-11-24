-- P01. What are the average and variance of the pore limiting diameter for UiO-66?
WITH uio AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')
SELECT coalesce(g.source, 'ALL SOURCES') AS source,
       coalesce(g.method, 'all methods pooled') AS method,
       count(*) AS n_profiles,
       count(DISTINCT g.framework_id) AS materials,
       round(avg(g.pld)::numeric, 4) AS mean_pld_angstrom,
       round(var_pop(g.pld)::numeric, 4) AS variance_pop,
       round(var_samp(g.pld)::numeric, 4) AS variance_samp,
       string_agg(DISTINCT g.native_key, ', ') AS structures
FROM mofs_qa.geometry g JOIN uio USING (framework_id)
WHERE g.pld >= 0
GROUP BY GROUPING SETS ((g.source, g.method), ())
ORDER BY (g.source IS NULL), g.source, g.method
