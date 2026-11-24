-- N15. Which structures carry a quality warning, and how many are there per database?
SELECT p.source, r.quality, count(DISTINCT r.representation_id) AS representations
FROM mofs_qa.representations r JOIN mofs_qa.representation_provenance p USING (representation_id)
GROUP BY 1, 2 ORDER BY 1, 3 DESC
