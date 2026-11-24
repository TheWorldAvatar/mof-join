-- M21. Which hypothetical MOFs have since been synthesised?
SELECT m.origin_category, count(*) AS materials,
       (array_agg(m.framework_id ORDER BY m.framework_id))[1:10] AS example_mof_ids
FROM mofs_qa.frameworks m
WHERE m.origin_category IN ('mixed_evidence', 'modified_model')
GROUP BY 1
