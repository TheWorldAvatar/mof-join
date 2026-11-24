-- P12. What pore metrics are recorded for HKUST-1?
SELECT g.source, g.method, count(*) AS profiles, count(DISTINCT g.framework_id) AS materials,
       round(min(g.pld)::numeric, 2) || ' - ' || round(max(g.pld)::numeric, 2) AS pld_range_A,
       round(min(g.lcd)::numeric, 2) || ' - ' || round(max(g.lcd)::numeric, 2) AS lcd_range_A,
       round(min(g.lfpd)::numeric, 2) || ' - ' || round(max(g.lfpd)::numeric, 2) AS lfpd_range_A,
       round(min(g.void_fraction)::numeric, 3) || ' - ' || round(max(g.void_fraction)::numeric, 3) AS void_fraction_range,
       round(min(g.surface_area)::numeric, 0) || ' - ' || round(max(g.surface_area)::numeric, 0) AS surface_area_range_m2_g,
       round(min(g.pore_volume)::numeric, 3) || ' - ' || round(max(g.pore_volume)::numeric, 3) AS pore_volume_range_cm3_g
FROM mofs_qa.geometry g
WHERE g.framework_id = ANY (ARRAY(SELECT framework_id FROM mofs_qa.names WHERE alias IN ('hkust-1', 'hkust1', 'cu-btc', 'cubtc', 'mof-199', 'cu3(btc)2')))
GROUP BY 1, 2 ORDER BY 1, 2
