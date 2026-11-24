SELECT o.source, o.property, o.raw_unit AS source_unit, o.unit AS stored_unit,
       s.om_unit AS source_om_unit, u.om_unit AS stored_om_unit, count(*) AS n_values
FROM mofs_qa.base_observations o
LEFT JOIN mofs_ext.units_om s ON s.symbol = o.raw_unit AND s.om_unit IS NOT NULL
LEFT JOIN mofs_ext.units_om u ON u.symbol = o.unit AND u.om_unit IS NOT NULL
WHERE o.observation_id IS NOT NULL AND o.source IS NOT NULL AND o.property IS NOT NULL AND o.unit IS NOT NULL
  AND coalesce(o.raw_unit, '') <> '' AND o.raw_unit <> o.unit
GROUP BY 1, 2, 3, 4, 5, 6
