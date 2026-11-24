-- M04. For MOFs that WS24 measures as water-stable, how often does CoRE MOF 2025's predicted label (above 0.5) agree?
WITH ws AS (SELECT framework_id, min(value) AS lo, max(value) AS hi FROM mofs_qa.observations
            WHERE property = 'water_stability_ordinal' AND source = 'ws24' GROUP BY framework_id),
     core AS (SELECT framework_id, avg(value) AS p, count(*) AS n FROM mofs_qa.observations
              WHERE property = 'water_stability_probability_prediction' AND source = 'core2025' GROUP BY framework_id),
     j AS (SELECT ws.*, core.p, core.n FROM ws JOIN core USING (framework_id))
SELECT 'WS24 stable (all labels 3 or 4)' AS ws24_class,
       count(*) AS materials_with_core2025_prediction,
       count(*) FILTER (WHERE p > 0.5) AS core2025_predicts_stable,
       round(100.0 * count(*) FILTER (WHERE p > 0.5) / nullif(count(*), 0), 1) AS agreement_pct
FROM j WHERE lo >= 3
UNION ALL
SELECT 'WS24 unstable (all labels 1 or 2)', count(*), count(*) FILTER (WHERE p > 0.5),
       round(100.0 * count(*) FILTER (WHERE p <= 0.5) / nullif(count(*), 0), 1)
FROM j WHERE hi <= 2
UNION ALL
SELECT 'WS24 conflicting labels (excluded)', count(*), count(*) FILTER (WHERE p > 0.5), NULL
FROM j WHERE lo < 3 AND hi >= 3
