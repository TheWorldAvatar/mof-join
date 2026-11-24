-- P03. Which Zn-containing MOFs come from CoRE databases, and how do their source statistics compare with all Zn MOFs?
WITH zn AS (SELECT DISTINCT framework_id FROM mofs_qa.elements WHERE element = 'Zn'),
     z AS (SELECT e.source, e.framework_id FROM mofs_qa.entries e JOIN zn USING (framework_id))
SELECT count(DISTINCT framework_id) FILTER (WHERE source = 'core2019') AS zn_core2019,
       count(DISTINCT framework_id) FILTER (WHERE source = 'core2025') AS zn_core2025,
       count(DISTINCT framework_id) FILTER (WHERE source IN ('core2019', 'core2025')) AS zn_core_either,
       count(DISTINCT framework_id) AS zn_all,
       round(100.0 * count(DISTINCT framework_id) FILTER (WHERE source = 'core2019') / count(DISTINCT framework_id), 2) AS pct_core2019,
       round(100.0 * count(DISTINCT framework_id) FILTER (WHERE source = 'core2025') / count(DISTINCT framework_id), 2) AS pct_core2025,
       round(100.0 * count(DISTINCT framework_id) FILTER (WHERE source IN ('core2019', 'core2025')) / count(DISTINCT framework_id), 2) AS pct_core_either
FROM z
