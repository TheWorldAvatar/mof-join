-- N34. What is the water stability of a MOF called ZZZ-999?
SELECT (SELECT count(*) FROM mofs_qa.names WHERE alias IN ('zzz-999', 'zzz999')) AS materials_named_zzz_999,
       (SELECT count(*) FROM mofs_qa.entries WHERE native_key ILIKE '%zzz-999%' OR display_name ILIKE '%zzz-999%') AS records_named_zzz_999
