-- P04. How many experimental Cu-containing MOFs are recorded?
WITH cu AS (SELECT m.framework_id FROM mofs_qa.frameworks m
            WHERE m.experimental_evidence
              AND EXISTS (SELECT 1 FROM mofs_qa.elements e WHERE e.framework_id = m.framework_id AND e.element = 'Cu')),
     fam AS (SELECT DISTINCT c.framework_id, upper(left(c.value, 6)) AS family
             FROM mofs_qa.chemistry c JOIN cu USING (framework_id)
             WHERE c.namespace = 'csd_refcode' AND c.value ~* '^[A-Z]{6}')
SELECT (SELECT count(*) FROM cu) AS cu_experimental_materials,
       (SELECT count(DISTINCT family) FROM fam) AS cu_refcode_families,
       (SELECT count(DISTINCT framework_id) FROM fam) AS materials_with_a_refcode
