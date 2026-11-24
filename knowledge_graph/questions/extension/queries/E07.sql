SELECT p.source, s.origin, count(*) AS steps, count(s.temperature_k) AS with_temperature,
       min(s.temperature_k) - 273.15 AS min_c, avg(s.temperature_k) - 273.15 AS avg_c, max(s.temperature_k) - 273.15 AS max_c
FROM mofs_ext.syn_steps s JOIN mofs_qa.procedures p ON p.record_id = s.record_id
WHERE s.step_class = 'HeatChill' AND p.source IS NOT NULL AND s.origin IS NOT NULL
GROUP BY p.source, s.origin
