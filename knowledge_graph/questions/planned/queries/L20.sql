-- L20. How many Boyd–Woo structures are built on the pcu net?
SELECT count(*) AS boyd_records, count(*) FILTER (WHERE design_net = 'pcu') AS boyd_records_pcu,
       count(DISTINCT framework_id) FILTER (WHERE design_net = 'pcu') AS boyd_materials_pcu
FROM (SELECT e.framework_id, substring(e.native_key FROM '^str_m[0-9]+_o[0-9]+_o[0-9]+_([a-z0-9]+)_sym') AS design_net
      FROM mofs_qa.entries e WHERE e.source = 'boyd') x
