-- M23. Which hypothetical entries carry a CSD refcode, and are they synthesised or only built from that MOF?
WITH h AS (SELECT DISTINCT c.source, c.framework_id, m.origin_category
           FROM mofs_qa.chemistry c JOIN mofs_qa.frameworks m USING (framework_id)
           WHERE c.namespace IN ('csd_refcode', 'csd_refcode_candidate') AND m.hypothetical_evidence)
SELECT source, origin_category, count(*) AS hypothetical_materials_with_refcode_claim,
       count(*) FILTER (WHERE EXISTS (SELECT 1 FROM mofs_qa.entries e WHERE e.framework_id = h.framework_id AND e.source = 'csd')) AS also_have_csd_record
FROM h GROUP BY 1, 2 ORDER BY 3 DESC
