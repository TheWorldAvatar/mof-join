-- N28. Which aliases does the release hold for HKUST-1, and which database uses each?
WITH h AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('hkust-1', 'hkust1', 'cu-btc', 'cubtc', 'mof-199', 'cu3(btc)2'))
SELECT n.framework_id, count(DISTINCT n.label) AS aliases, string_agg(DISTINCT n.label, ' | ') AS alias_labels,
       (SELECT string_agg(source || '=' || k, ', ') FROM (SELECT source, count(*) k FROM mofs_qa.entries e WHERE e.framework_id = n.framework_id GROUP BY source) s) AS records_by_source
FROM mofs.names n JOIN h USING (framework_id)
GROUP BY n.framework_id ORDER BY aliases DESC
