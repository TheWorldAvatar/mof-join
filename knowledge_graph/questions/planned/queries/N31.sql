-- N31. How many QMOF entries belong to no provider collection?
SELECT source, coalesce(arc_provider_collection_member::text, 'NULL (absent)') AS provider_collection_member, count(*) AS records
FROM mofs_qa.entries WHERE source IN ('qmof', 'arc') GROUP BY 1, 2 ORDER BY 1, 2
