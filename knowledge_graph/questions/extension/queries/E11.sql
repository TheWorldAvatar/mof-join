SELECT source, method, sum(usable) AS with_net, sum(1 - usable) AS without_net
FROM (SELECT source, method_key AS method, 1 AS usable FROM mofs_qa.topologies
      UNION ALL
      SELECT source, method_key, 0 FROM mofs_ext.failed_topologies) x
WHERE source IS NOT NULL AND method IS NOT NULL
GROUP BY 1, 2
