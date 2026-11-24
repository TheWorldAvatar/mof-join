SELECT origin_category category,count(*) frameworks,sum(representations) representations FROM mofs_qa.framework_summary GROUP BY origin_category
