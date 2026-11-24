-- N27. What evidence links the NIST isotherms to Mg-MOF-74, and at what scope was each link made?
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('mg-mof-74', 'cpo-27-mg', 'mg-cpo-27'))
SELECT l.route AS link_evidence, c.gas, count(DISTINCT c.id) AS nist_isotherms, count(DISTINCT c.doi) AS papers
FROM mofs_qa.curves c JOIN mofs_qa.curve_links l ON l.isotherm_id = c.id JOIN m ON m.framework_id = l.framework_id
WHERE c.source = 'nist' GROUP BY 1, 2 ORDER BY 1, 3 DESC
