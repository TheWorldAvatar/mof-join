-- M17. Is HKUST-1 water-stable? (also MOF-5 and ZIF-8)
WITH m AS (SELECT DISTINCT 'HKUST-1' AS mof, framework_id FROM mofs_qa.names WHERE alias IN ('hkust-1', 'hkust1', 'cu-btc', 'cubtc', 'mof-199', 'cu3(btc)2')
           UNION SELECT DISTINCT 'MOF-5', framework_id FROM mofs_qa.names WHERE alias IN ('mof-5', 'irmof-1')
           UNION SELECT DISTINCT 'ZIF-8', framework_id FROM mofs_qa.names WHERE alias = 'zif-8')
SELECT m.mof, o.source, o.property, o.evidence_kind, o.method,
       count(*) AS n, string_agg(DISTINCT round(o.value::numeric, 3)::text, ', ') AS values
FROM mofs_qa.observations o JOIN m USING (framework_id)
WHERE o.property IN ('water_stability_ordinal', 'water_stability_probability_prediction')
GROUP BY 1, 2, 3, 4, 5 ORDER BY 1, 4, 2
