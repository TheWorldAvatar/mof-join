-- M02 (query 2 of 2). Which measured CO₂ isotherms near 298 K does NIST ISODB hold for Mg-MOF-74, and what uptake do they give at 0.15 bar?
SELECT context_json::jsonb #>> '{adsorbent,name}' AS nist_adsorbent_name, gas, count(*) AS isotherms
FROM mofs_qa.curves
WHERE source = 'nist' AND context_json::jsonb #>> '{adsorbent,name}' ILIKE ANY (ARRAY['%mof-74%', '%cpo-27%', '%dobdc%'])
GROUP BY 1, 2 ORDER BY 1, 2
