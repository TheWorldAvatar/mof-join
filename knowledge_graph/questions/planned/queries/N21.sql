-- N21. Which datasets take their structures from CoRE MOF 2019, and which models are trained on it?
WITH rp AS (SELECT DISTINCT representation_id, source FROM mofs_qa.representation_provenance),
     shared AS (SELECT b.source AS other_source, count(DISTINCT a.representation_id) AS shared_representations
                FROM rp a JOIN rp b ON a.representation_id = b.representation_id AND b.source <> a.source
                WHERE a.source = 'core2019' GROUP BY 1),
     rel AS (SELECT CASE WHEN l.source = 'core2019' THEN r2.source ELSE l.source END AS other_source, x.relation, count(*) AS n
             FROM mofs_qa.relationships x JOIN rp l ON l.representation_id = x.left_representation
             JOIN rp r2 ON r2.representation_id = x.right_representation
             WHERE (l.source = 'core2019') <> (r2.source = 'core2019') GROUP BY 1, 2)
SELECT coalesce(s.other_source, r.other_source) AS other_source, s.shared_representations,
       string_agg(r.relation || '=' || r.n, ', ') AS structural_relationships_to_core2019
FROM shared s FULL JOIN rel r ON r.other_source = s.other_source
GROUP BY 1, 2 ORDER BY 1
