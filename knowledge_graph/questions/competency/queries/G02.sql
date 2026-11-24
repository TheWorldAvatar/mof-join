SELECT count(*) frameworks FROM mofs_qa.frameworks m WHERE experimental_evidence AND EXISTS(SELECT 1 FROM mofs_qa.elements e WHERE e.framework_id=m.framework_id AND element='Cu')
