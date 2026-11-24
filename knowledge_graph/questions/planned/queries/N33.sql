-- N33. Explain what open metal sites are and why they matter for CO₂ adsorption.
SELECT source, namespace, count(*) AS open_metal_site_claims
FROM mofs_qa.chemistry WHERE namespace ILIKE '%oms%' OR namespace ILIKE '%open_metal%' OR namespace ILIKE '%openmetal%'
GROUP BY 1, 2 ORDER BY 1
