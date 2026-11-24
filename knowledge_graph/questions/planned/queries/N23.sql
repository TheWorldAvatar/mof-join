-- N23. Which databases share structures with QMOF, and does that mean their values can be compared directly?
WITH rp AS (SELECT DISTINCT representation_id, source FROM mofs_qa.representation_provenance),
     q AS (SELECT DISTINCT representation_id FROM rp WHERE source = 'qmof')
SELECT b.source AS other_source, count(DISTINCT b.representation_id) AS identical_representations_shared_with_qmof,
       (SELECT count(DISTINCT x.framework_id) FROM mofs_qa.entries x JOIN mofs_qa.entries y USING (framework_id)
         WHERE x.source = 'qmof' AND y.source = b.source) AS materials_shared_with_qmof
FROM q JOIN rp b USING (representation_id) WHERE b.source <> 'qmof'
GROUP BY 1 ORDER BY 2 DESC
