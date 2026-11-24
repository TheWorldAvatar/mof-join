-- Pick test refcodes for the CSD vs CoRE pore-size (PLD) gap.
-- Per-refcode median PLD from CSD (csd_final), CoRE 2019 and CoRE 2025, joined on refcode.
-- Strata (deterministic pseudo-random order by md5(refcode)):
--   gap     CSD PLD <= 2 A and CoRE 2019 >= CSD + 2 A, CoRE 2019 and 2025 within 0.5 A   (12)
--   both    CSD PLD <= 2 A and CoRE 2019 <= 2.5 A                                       (4)
--   control CSD PLD > 3 A and |CoRE 2019 - CSD| < 0.8 A                                  (6)
-- Output stays on this machine (CCDC licence: no per-refcode CSD rows leave it).
WITH csd AS (
  SELECT upper(trim("CSD refcode")) AS refcode,
         percentile_cont(0.5) WITHIN GROUP (ORDER BY "pore_limiting_diameter"::float) AS pld_csd
  FROM csd_final WHERE "pore_limiting_diameter" IS NOT NULL AND "pore_limiting_diameter"::float >= 0
  GROUP BY 1),
c19 AS (
  SELECT upper(trim(csd_refcode)) AS refcode,
         percentile_cont(0.5) WITHIN GROUP (ORDER BY "PLD"::float) AS pld_c19
  FROM core2019final WHERE "PLD" IS NOT NULL AND csd_refcode IS NOT NULL GROUP BY 1),
c25 AS (
  SELECT upper(trim(csd_refcode)) AS refcode,
         percentile_cont(0.5) WITHIN GROUP (ORDER BY "PLD (Å)"::float) AS pld_c25
  FROM "CR_CoRE_MOF_2025_merged_output" WHERE "PLD (Å)" IS NOT NULL AND csd_refcode IS NOT NULL GROUP BY 1),
j AS (
  SELECT csd.refcode, pld_csd, pld_c19, pld_c25
  FROM csd JOIN c19 USING (refcode) LEFT JOIN c25 USING (refcode)),
s AS (
  SELECT *, CASE
      WHEN pld_csd <= 2 AND pld_c19 >= pld_csd + 2 AND (pld_c25 IS NULL OR abs(pld_c25 - pld_c19) <= 0.5) THEN 'gap'
      WHEN pld_csd <= 2 AND pld_c19 <= 2.5 THEN 'both'
      WHEN pld_csd > 3 AND abs(pld_c19 - pld_csd) < 0.8 THEN 'control'
    END AS stratum,
    row_number() OVER (PARTITION BY CASE
      WHEN pld_csd <= 2 AND pld_c19 >= pld_csd + 2 AND (pld_c25 IS NULL OR abs(pld_c25 - pld_c19) <= 0.5) THEN 'gap'
      WHEN pld_csd <= 2 AND pld_c19 <= 2.5 THEN 'both'
      WHEN pld_csd > 3 AND abs(pld_c19 - pld_csd) < 0.8 THEN 'control' END
      ORDER BY md5(refcode)) AS rk
  FROM j)
SELECT stratum, refcode, round(pld_csd::numeric, 3) AS pld_csd,
       round(pld_c19::numeric, 3) AS pld_core2019, round(pld_c25::numeric, 3) AS pld_core2025
FROM s
WHERE (stratum = 'gap' AND rk <= 12) OR (stratum = 'both' AND rk <= 4) OR (stratum = 'control' AND rk <= 6)
ORDER BY stratum, rk;
