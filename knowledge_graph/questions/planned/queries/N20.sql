-- N20. How many SynMOF procedures are flagged as probably a ligand synthesis rather than a MOF synthesis?
SELECT (SELECT count(*) FROM mofs_qa.procedures WHERE source = 'synmof') AS synmof_procedures,
       (SELECT count(*) FROM information_schema.columns WHERE table_schema LIKE 'mofs%' AND column_name ILIKE '%ligand%') AS ligand_synthesis_flag_columns,
       (SELECT count(*) FROM mofs_qa.procedures WHERE source = 'synmof' AND context_json ILIKE '%ligand%') AS synmof_rows_mentioning_ligand
