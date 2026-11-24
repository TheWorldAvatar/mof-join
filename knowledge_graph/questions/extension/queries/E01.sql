SELECT d.property, d.canonical_unit, u.om_unit
FROM mofs_qa.property_definitions d
LEFT JOIN mofs_ext.units_om u ON u.symbol = d.canonical_unit AND u.om_unit IS NOT NULL
WHERE d.property IS NOT NULL
