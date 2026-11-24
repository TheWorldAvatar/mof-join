-- N14. How many structures are not three-dimensionally periodic, or have an unconfirmed dimensionality?
SELECT coalesce(dimension_status, 'TOTAL') AS dimension_status, count(*) AS representations, count(DISTINCT framework_id) AS materials
FROM mofs_qa.representations GROUP BY ROLLUP (dimension_status) ORDER BY 2 DESC
