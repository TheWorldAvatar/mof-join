-- N19. Which Park procedures have a product name that cannot be used to match a material?
SELECT count(*) AS park_procedures_retained,
       count(*) FILTER (WHERE coalesce(product_name, '') = '') AS without_product_name,
       count(*) FILTER (WHERE product_name ~ '^\s*(compound|complex)?\s*[0-9a-z]{1,3}\s*$') AS product_name_is_only_a_label,
       (SELECT count(*) FROM mofs.procedures pr WHERE pr.record_id NOT IN (SELECT record_id FROM mofs_qa.procedures)
           AND pr.context_json LIKE '{"name"%') AS park_procedures_not_retained,
       (SELECT count(*) FROM information_schema.columns WHERE table_schema LIKE 'mofs%' AND column_name ILIKE '%usable%') AS product_name_usable_columns
FROM mofs_qa.procedures WHERE source = 'park'
