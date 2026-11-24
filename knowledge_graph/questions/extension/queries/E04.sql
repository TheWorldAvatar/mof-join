SELECT ch.method, count(DISTINCT c.unit_key) AS linkers,
       count(DISTINCT c.unit_key) FILTER (WHERE mt.experimental_evidence) AS in_experimental,
       count(DISTINCT c.unit_key) FILTER (WHERE mt.hypothetical_evidence) AS in_hypothetical
FROM mofs_ext.building_unit_claims c
JOIN mofs_ext.building_units bu ON bu.unit_key = c.unit_key AND bu.role = 'linker'
JOIN mofs_qa.chemistry ch ON ch.claim_id = c.claim_id
LEFT JOIN mofs_qa.frameworks mt ON mt.framework_id = ch.framework_id
WHERE ch.method IS NOT NULL AND ch.framework_id IS NOT NULL
GROUP BY ch.method
