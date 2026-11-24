-- M12. How many structures does ARC-MOF contain, experimental and hypothetical?
SELECT CASE WHEN m.experimental_evidence AND m.hypothetical_evidence THEN 'mixed (both)'
            WHEN m.experimental_evidence THEN 'experimental' WHEN m.hypothetical_evidence THEN 'hypothetical'
            ELSE m.origin_category END AS evidence,
       count(*) AS arc_records,
       count(*) FILTER (WHERE e.native_key !~ '_repeat$') AS arc_records_without_repeat,
       count(DISTINCT e.framework_id) AS arc_materials
FROM mofs_qa.entries e JOIN mofs_qa.frameworks m USING (framework_id)
WHERE e.source = 'arc'
GROUP BY ROLLUP (1) ORDER BY 1
