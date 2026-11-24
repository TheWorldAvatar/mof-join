-- N29. How many materials are experimental, hypothetical, mixed, and modified?
SELECT coalesce(origin_category, 'TOTAL') AS origin_category, count(*) AS materials,
       count(*) FILTER (WHERE experimental_evidence) AS with_experimental_evidence,
       count(*) FILTER (WHERE hypothetical_evidence) AS with_hypothetical_evidence
FROM mofs_qa.frameworks GROUP BY ROLLUP (origin_category) ORDER BY 2
