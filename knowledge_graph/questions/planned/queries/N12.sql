-- N12. Is the CoRE MOF 2025 structure for ZIF-8 the deposited structure, a cleaned one, or an optimised one?
WITH z AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias = 'zif-8')
SELECT p.source_key, r.framework_id, p.representation_origin, p.material_origin, p.evidence,
       r.quality, r.hydrogen_policy, r.dimension_status
FROM mofs_qa.representation_provenance p JOIN mofs_qa.representations r USING (representation_id) JOIN z ON z.framework_id = r.framework_id
WHERE p.source = 'core2025' ORDER BY p.source_key
