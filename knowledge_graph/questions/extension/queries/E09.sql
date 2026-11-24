SELECT 'step' AS what, split_part(substr(condition_note, strpos(condition_note, '(') + 1), ')', 1) AS kind, count(DISTINCT step_id) AS n
FROM mofs_ext.syn_steps WHERE condition_note IS NOT NULL GROUP BY 2
UNION ALL SELECT 'amount', note, count(DISTINCT amount_id) FROM mofs_ext.syn_amounts WHERE note IS NOT NULL GROUP BY 2
UNION ALL SELECT 'procedure', 'likely ligand synthesis', count(*) FROM mofs_ext.syn_procedure_flags WHERE likely_ligand_synthesis HAVING count(*) > 0
UNION ALL SELECT 'procedure', 'product name not usable', count(*) FROM mofs_ext.syn_procedure_flags WHERE NOT product_name_usable HAVING count(*) > 0
