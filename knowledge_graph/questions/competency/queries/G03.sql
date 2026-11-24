SELECT DISTINCT s.source,s.field,s.value spacegroup FROM mofs_qa.crystal_metadata s WHERE s.framework_id IN (SELECT framework_id FROM mofs_qa.names WHERE alias='dut-67')
