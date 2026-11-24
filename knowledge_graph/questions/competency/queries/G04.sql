SELECT DISTINCT source,method_key method,topology FROM mofs_qa.topologies WHERE framework_id IN (SELECT framework_id FROM mofs_qa.names WHERE alias='zif-8')
