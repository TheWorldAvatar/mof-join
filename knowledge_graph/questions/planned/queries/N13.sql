-- N13. How many QMOF structures keep hydrogens as deposited, and how many have hydrogens added?
SELECT coalesce(r.hydrogen_policy, 'TOTAL') AS hydrogen_policy, count(*) AS qmof_representations
FROM mofs_qa.representations r
JOIN (SELECT DISTINCT representation_id FROM mofs_qa.representation_provenance WHERE source = 'qmof') q USING (representation_id)
GROUP BY ROLLUP (r.hydrogen_policy) ORDER BY 2
