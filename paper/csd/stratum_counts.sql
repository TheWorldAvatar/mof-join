-- Aggregates only: how many shared refcodes fall in each stratum (same definitions as pick_candidates.sql).
WITH csd AS (SELECT upper(trim("CSD refcode")) refcode, percentile_cont(0.5) WITHIN GROUP (ORDER BY "pore_limiting_diameter"::float) pld_csd
             FROM csd_final WHERE "pore_limiting_diameter" IS NOT NULL AND "pore_limiting_diameter"::float >= 0 GROUP BY 1),
     c19 AS (SELECT upper(trim(csd_refcode)) refcode, percentile_cont(0.5) WITHIN GROUP (ORDER BY "PLD"::float) pld_c19
             FROM core2019final WHERE "PLD" IS NOT NULL AND csd_refcode IS NOT NULL GROUP BY 1),
     j AS (SELECT * FROM csd JOIN c19 USING (refcode))
SELECT CASE WHEN pld_csd <= 2 AND pld_c19 >= pld_csd + 2 THEN 'gap'
            WHEN pld_csd <= 2 AND pld_c19 <= 2.5 THEN 'both'
            WHEN pld_csd > 3 AND abs(pld_c19 - pld_csd) < 0.8 THEN 'control' ELSE 'other' END stratum,
       count(*) n, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY pld_c19 - pld_csd)::numeric, 2) median_gap
FROM j GROUP BY 1 ORDER BY 1;
