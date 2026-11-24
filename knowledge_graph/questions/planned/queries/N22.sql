-- N22. Which dataset were CoRE MOF 2025's predicted water-stability values trained on?
SELECT o.source, o.property, o.evidence_kind, o.method, count(*) AS observations,
       (SELECT count(*) FROM information_schema.columns WHERE table_schema LIKE 'mofs%'
          AND (column_name ILIKE '%upstream%' OR column_name ILIKE '%trained%')) AS training_lineage_columns,
       min(left(o.context_json, 300)) AS example_context
FROM mofs_qa.observations o
WHERE o.source = 'core2025' AND o.property = 'water_stability_probability_prediction'
GROUP BY 1, 2, 3, 4
