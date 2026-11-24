-- M08 (query 2 of 2). Which paper does SynMOF cite for the synthesis of UiO-66?
SELECT count(*) AS synmof_procedures, count(*) FILTER (WHERE coalesce(doi, '') <> '') AS with_a_doi,
       count(*) FILTER (WHERE context_json ILIKE '%doi%') AS with_doi_in_source_row
FROM mofs_qa.procedures WHERE source = 'synmof'
