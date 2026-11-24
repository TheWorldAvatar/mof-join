-- N30. How many materials contain both Zr and Hf?
SELECT count(*) AS materials_with_zr_and_hf
FROM (SELECT framework_id FROM mofs_qa.elements WHERE element = 'Zr'
      INTERSECT SELECT framework_id FROM mofs_qa.elements WHERE element = 'Hf') x
