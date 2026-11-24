-- N11. What relationships does the release record between ARC-MOF DB0-m2_o3_o14_f0_pcu.sym.65 and other structures?
WITH rep AS (SELECT DISTINCT representation_id FROM mofs.structure_files
             WHERE source = 'arc' AND native_key = 'DB0-m2_o3_o14_f0_pcu.sym.65'),
     rel AS (SELECT relation, right_representation AS other FROM mofs_qa.relationships WHERE left_representation IN (SELECT representation_id FROM rep)
             UNION ALL
             SELECT relation, left_representation FROM mofs_qa.relationships WHERE right_representation IN (SELECT representation_id FROM rep))
SELECT (SELECT string_agg(representation_id, ', ') FROM rep) AS representation,
       (SELECT string_agg(DISTINCT f.source || ':' || f.native_key, ', ') FROM mofs.structure_files f
         WHERE f.representation_id IN (SELECT representation_id FROM rep)) AS records_sharing_this_representation,
       (SELECT count(*) FROM rel) AS structural_relationship_links,
       (SELECT string_agg(DISTINCT relation, ', ') FROM rel) AS relation_types
