-- The release interface separates retention, reference associations and identity.
CREATE OR REPLACE VIEW mofs_release.frameworks AS
SELECT coalesce(c.framework_id,m.mof_id) AS framework_id,
       array_agg(m.mof_id ORDER BY m.mof_id) AS legacy_mof_ids
FROM mofs.mofs m LEFT JOIN mofs_release.framework_corrections c
  ON c.legacy_mof_id=m.mof_id
GROUP BY 1;
COMMENT ON VIEW mofs_release.frameworks IS
'Accepted structural grouping IDs, with reviewed ARC corrections. These are not measured samples or solvent-specific physical material IDs.';

CREATE OR REPLACE VIEW mofs_release.structures AS
SELECT r.*,coalesce(c.framework_id,r.mof_id) AS framework_id
FROM mofs.representations r LEFT JOIN mofs_release.framework_corrections c
  ON c.legacy_mof_id=r.mof_id;
CREATE OR REPLACE VIEW mofs_release.structure_provenance AS
SELECT * FROM mofs.representation_provenance;
CREATE OR REPLACE VIEW mofs_release.reference_structures AS
SELECT c.*,m.artifact,m.member,m.sha256,m.cif,
       e.entity_id,a.mof_id AS legacy_mof_id,
       coalesce(f.framework_id,a.mof_id) AS framework_id,
       CASE WHEN a.mof_id IS NOT NULL THEN 'accepted_structural_group'
            ELSE 'deposited_reference_only' END AS assignment_status
FROM mofs_reported.csd c JOIN mofs_reported.csd_models m USING(refcode)
LEFT JOIN mofs.entries e ON e.source='csd' AND e.native_key=c.refcode
LEFT JOIN mofs.accepted_entries a USING(entity_id)
LEFT JOIN mofs_release.framework_corrections f ON f.legacy_mof_id=a.mof_id;
COMMENT ON VIEW mofs_release.reference_structures IS
'All exported CSD models, including disordered structures. A reference-only model is not a new accepted unique MOF or a validated ordered geometry.';

CREATE OR REPLACE VIEW mofs_release.reported_records AS
SELECT r.*,t.artifact,t.locator AS table_locator,t.headers,t.role
FROM mofs_reported.record_values r JOIN mofs_reported.tables t USING(table_id,dataset);
CREATE OR REPLACE VIEW mofs_release.reported_fields AS
SELECT r.dataset,r.row_id,f.field,f.value,'source_reported'::text AS status
FROM mofs_release.reported_records r CROSS JOIN LATERAL (
    SELECT key AS field,value FROM jsonb_each(
        CASE WHEN jsonb_typeof(r.payload)='object' THEN r.payload ELSE '{}'::jsonb END)
    UNION ALL
    SELECT coalesce(r.headers->>(v.ordinality::integer-1),
                    'column_'||v.ordinality),v.value
    FROM jsonb_array_elements(
        CASE WHEN jsonb_typeof(r.payload)='array' THEN r.payload ELSE '[]'::jsonb END)
        WITH ORDINALITY v(value,ordinality)
) f;
COMMENT ON VIEW mofs_release.reported_fields IS
'All extracted fields, linked or unlinked, in source units and context. This view does not assert that every field is a normalized scientific property.';

CREATE OR REPLACE VIEW mofs_release.accepted_reference_links AS
SELECT l.* FROM mofs_reported.links l
WHERE confidence IN ('high','medium')
  AND relation IN ('material_reference','source_reported_reference')
  AND NOT EXISTS (
      SELECT 1 FROM mofs_reported.synmof s WHERE l.source='synmof'
      AND s.row_id=l.subject_id AND s.assessment<>'source_reported'
  );
CREATE MATERIALIZED VIEW IF NOT EXISTS mofs_release.reference_index AS
SELECT DISTINCT substring(i.key FROM 5) AS refcode,
       substring(i.key FROM 5 FOR 6) AS family,i.key,
       coalesce(c.framework_id,i.mof_id) AS framework_id
FROM mofs.identifiers i LEFT JOIN mofs_release.framework_corrections c
  ON c.legacy_mof_id=i.mof_id
WHERE i.key ~ '^CSD:[A-Z]{6}([0-9]{2})?$';
CREATE INDEX IF NOT EXISTS reference_index_full ON mofs_release.reference_index(refcode);
CREATE INDEX IF NOT EXISTS reference_index_family ON mofs_release.reference_index(family);
CREATE OR REPLACE VIEW mofs_release.reference_frameworks AS
SELECT DISTINCT l.source,l.subject_id,l.target_refcode,l.target_scope,
       l.relation,l.confidence,l.method,i.framework_id,
       i.key AS matched_identifier
FROM mofs_release.accepted_reference_links l
JOIN mofs_release.reference_index i ON
  (l.target_scope='full_refcode' AND i.refcode=l.target_refcode)
  OR (l.target_scope='refcode_family' AND i.family=l.target_refcode);
COMMENT ON VIEW mofs_release.reference_frameworks IS
'Reference associations may have multiple targets. Never use their row count as a measurement count, or silently transfer an observation to an exact structural model.';

CREATE OR REPLACE VIEW mofs_release.park_procedures AS
SELECT p.*,r.payload AS reported_data
FROM mofs_reported.park p JOIN mofs_reported.record_values r
  ON r.dataset='park' AND r.row_id=p.row_id
WHERE p.duplicate_of IS NULL;
CREATE OR REPLACE VIEW mofs_release.park_all_rows AS
SELECT p.*,r.payload AS reported_data
FROM mofs_reported.park p JOIN mofs_reported.record_values r
  ON r.dataset='park' AND r.row_id=p.row_id;
CREATE OR REPLACE VIEW mofs_release.synmof_structures AS
SELECT s.*,r.payload AS reported_data
FROM mofs_reported.synmof s JOIN mofs_reported.record_values r
  ON r.dataset='synmof' AND r.row_id=s.row_id WHERE variant='A';
CREATE OR REPLACE VIEW mofs_release.synmof_conditions AS
SELECT s.*,r.payload AS reported_data
FROM mofs_reported.synmof s JOIN mofs_reported.record_values r
  ON r.dataset='synmof' AND r.row_id=s.row_id;
COMMENT ON VIEW mofs_release.synmof_conditions IS
'A, M and Me are source table variants, not three independent experiments. Structure counts use synmof_structures; flagged non-MOF and conflicting rows remain reported data.';

CREATE OR REPLACE VIEW mofs_release.nist_curves AS
SELECT * FROM mofs_reported.nist_curves;
CREATE OR REPLACE VIEW mofs_release.nist_adsorbents AS
SELECT DISTINCT adsorbent_key,adsorbent_name FROM mofs_reported.nist_curves
UNION
SELECT r.payload->>'hashkey',r.payload->>'name'
FROM mofs_reported.record_values r JOIN mofs_reported.tables t USING(table_id)
WHERE r.dataset='nist' AND t.locator LIKE '%::Adsorbents';
CREATE OR REPLACE VIEW mofs_release.nist_points AS
SELECT c.row_id AS curve_row_id,c.isotherm_id,c.adsorbent_key,
       point.ordinality AS point_number,point.value AS reported_point,
       c.pressure_unit,c.adsorption_unit
FROM mofs_reported.nist_curves c JOIN mofs_reported.record_values r
  ON r.dataset='nist' AND r.row_id=c.row_id
CROSS JOIN LATERAL jsonb_array_elements(r.payload->'isotherm_data')
  WITH ORDINALITY point(value,ordinality);
CREATE OR REPLACE VIEW mofs_release.nist_co2_curves AS
SELECT c.*,jsonb_array_length(gases)>1 AS mixture
FROM mofs_reported.nist_curves c
WHERE EXISTS (
    SELECT 1 FROM jsonb_array_elements(c.gases) gas
    WHERE gas->>'InChIKey'='CURLTUGMZLYLDI-UHFFFAOYSA-N'
       OR lower(gas->>'name') IN ('carbon dioxide','co2')
);
COMMENT ON VIEW mofs_release.nist_co2_curves IS
'CO2-containing curves, including mixtures explicitly marked as such. Use WHERE NOT mixture for pure CO2. Experimental versus simulated is determined by category, not inferred from a name or refcode.';

CREATE OR REPLACE VIEW mofs_release.bio_classification AS
SELECT b.*,a.mof_id,coalesce(f.framework_id,a.mof_id) AS framework_id
FROM mofs_reported.bio_labels b
LEFT JOIN mofs.entries e ON e.source='bio' AND e.native_key=b.refcode
LEFT JOIN mofs.accepted_entries a USING(entity_id)
LEFT JOIN mofs_release.framework_corrections f ON f.legacy_mof_id=a.mof_id;
COMMENT ON VIEW mofs_release.bio_classification IS
'Provider screening categories inferred from the safe/less_toxic source filenames; these do not establish experimental biocompatibility or medical safety.';

CREATE OR REPLACE VIEW mofs_release.core2025_refcodes AS
SELECT source_key,origin,subset,refcode,'provider_direct'::text AS evidence,
       mof_id,representation_id,decision FROM mofs.core2025_import_audit
WHERE refcode IS NOT NULL AND refcode<>'';
CREATE OR REPLACE VIEW mofs_release.core2025_associated_refcodes AS
SELECT e.entity_id,e.native_key,a.mof_id,i.key AS identifier,
       'associated_through_legacy_group'::text AS evidence
FROM mofs.entries e JOIN mofs.accepted_entries a USING(entity_id)
JOIN mofs.identifiers i USING(mof_id)
WHERE e.source='core2025' AND i.key LIKE 'CSD:%';

CREATE OR REPLACE VIEW mofs_release.saved_record_links AS
SELECT DISTINCT r.dataset,r.row_id,rl.entity_id,a.mof_id AS legacy_mof_id,
       coalesce(c.framework_id,a.mof_id) AS framework_id,a.assignment_scope
FROM mofs_reported.rows r JOIN mofs.record_links rl ON rl.record_id=r.base_record_id
JOIN mofs.accepted_entries a USING(entity_id)
LEFT JOIN mofs_release.framework_corrections c ON c.legacy_mof_id=a.mof_id;
COMMENT ON VIEW mofs_release.saved_record_links IS
'Accepted source-row assignments carried forward from the reference release. Additional reference links are separate; no new name or DOI match overwrites these saved decisions.';

CREATE OR REPLACE FUNCTION mofs_reported.finite_number(value text)
RETURNS double precision LANGUAGE plpgsql IMMUTABLE STRICT AS $$
DECLARE n double precision;
BEGIN
    n:=value::double precision;
    IF n='NaN'::double precision OR abs(n)='Infinity'::double precision THEN
        RETURN NULL;
    END IF;
    RETURN n;
EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN
    RETURN NULL;
END;
$$;
CREATE OR REPLACE VIEW mofs_release.boyd_pore_properties AS
SELECT r.row_id,r.payload->>0 AS structure_key,
       mofs_reported.finite_number(r.payload->>34) AS largest_cavity_diameter,
       mofs_reported.finite_number(r.payload->>35) AS pore_limiting_diameter,
       mofs_reported.finite_number(r.payload->>36) AS free_path_cavity_diameter,
       'angstrom'::text AS unit,'provider_header_rotation_v1'::text AS method,
       'inferred_mapping_from_order_and_independent_geometry'::text AS status
FROM mofs_reported.record_values r JOIN mofs_reported.tables t USING(table_id)
WHERE r.dataset='boyd' AND t.locator LIKE '%!all_MOFs_screening_data.csv'
  AND t.headers->>34='largest_free_sphere_diameter [A]'
  AND t.headers->>35='largest_included_sphere_along_free_sphere_path_diameter [A]'
  AND t.headers->>36='largest_included_sphere_diameter [A]'
  AND mofs_reported.finite_number(r.payload->>35)>=0
  AND mofs_reported.finite_number(r.payload->>34)>=
      mofs_reported.finite_number(r.payload->>36)
  AND mofs_reported.finite_number(r.payload->>36)>=
      mofs_reported.finite_number(r.payload->>35);
COMMENT ON VIEW mofs_release.boyd_pore_properties IS
'Explicit inferred rotation of the three supplied headers; not a fresh calculation or sorting of each row. Invalid/sentinel rows remain in reported_records.';
CREATE OR REPLACE VIEW mofs_release.boyd_observations AS
SELECT 'boyd-pore:'||p.row_id||':'||v.property AS observation_key,a.mof_id,
       NULL::text AS representation_id,e.entity_id,v.property,v.value,p.unit,p.method,
       CASE WHEN a.mof_id IS NULL THEN 'unlinked_source_record'
            ELSE 'source_structure' END AS assignment_scope,
       'boyd_provider'::text AS origin,p.status,
       jsonb_build_object('source_row_id',p.row_id,'source_key',p.structure_key,
                          'interpretation','explicit_header_rotation') AS context,
       coalesce(f.framework_id,a.mof_id) AS framework_id
FROM mofs_release.boyd_pore_properties p
CROSS JOIN LATERAL (VALUES
    ('largest_cavity_diameter',p.largest_cavity_diameter),
    ('pore_limiting_diameter',p.pore_limiting_diameter),
    ('free_path_cavity_diameter',p.free_path_cavity_diameter)
) v(property,value)
LEFT JOIN mofs.entries e ON e.source='boyd' AND e.native_key=p.structure_key
LEFT JOIN mofs.accepted_entries a USING(entity_id)
LEFT JOIN mofs_release.framework_corrections f ON f.legacy_mof_id=a.mof_id;

CREATE OR REPLACE VIEW mofs_release.fragments AS
SELECT r.mof_id,coalesce(c.framework_id,r.mof_id) AS framework_id,
       r.source,r.group_id,r.mofid_status,r.attachment,r.method_commit,
       f.role,f.ordinal,f.raw_smiles,f.canonical_smiles,f.parses,f.sanitizes,
       f.placeholder,f.contains_carbon,f.accepted
FROM mofs_recovered.fragment_runs r
JOIN mofs_recovered.fragment_outputs f USING(group_id)
LEFT JOIN mofs_release.framework_corrections c ON c.legacy_mof_id=r.mof_id;
COMMENT ON VIEW mofs_release.fragments IS
'Computed fragments with method and quality flags. RDKit sanitation is reported separately and is not a universal validity test for metal-containing nodes.';

CREATE OR REPLACE VIEW mofs_release.arc_entries AS
SELECT e.entity_id,e.native_key,
       regexp_replace(e.native_key,'_repeat$','') AS structure_key,
       e.native_key LIKE '%\_repeat' AS repeat_calculation,
       CASE WHEN e.native_key LIKE '%\_repeat' THEN 'REPEAT' END AS charge_method,
       a.mof_id AS legacy_mof_id,coalesce(f.framework_id,a.mof_id) AS framework_id,
       b.provider_selected,b.provider_subdatabase,
       e.native_key LIKE 'DB0-m29\_%' AS withdrawn_m29
FROM mofs.entries e JOIN mofs.accepted_entries a USING(entity_id)
LEFT JOIN mofs_release.framework_corrections f ON f.legacy_mof_id=a.mof_id
LEFT JOIN mofs_reported.arc_membership b
  ON regexp_replace(b.structure_key,'\.cif$','')=
     regexp_replace(e.native_key,'_repeat$','')
WHERE e.source='arc';
CREATE OR REPLACE VIEW mofs_release.arc_structures AS
SELECT structure_key,framework_id,bool_or(repeat_calculation) AS has_repeat_calculation,
       bool_or(provider_selected) AS provider_selected,
       bool_or(withdrawn_m29) AS withdrawn_m29
FROM mofs_release.arc_entries GROUP BY structure_key,framework_id;
COMMENT ON VIEW mofs_release.arc_structures IS
'REPEAT calculation records are grouped with their source structure. Provider membership is a separate selection flag; unselected does not mean structurally invalid. Withdrawn m29 structures remain historical records.';

CREATE OR REPLACE VIEW mofs_release.historical_properties AS
SELECT o.*,coalesce(f.framework_id,o.mof_id) AS framework_id
FROM mofs_context.all_observations o
LEFT JOIN mofs_release.framework_corrections f ON f.legacy_mof_id=o.mof_id;
CREATE OR REPLACE VIEW mofs_release.properties AS
SELECT o.* FROM mofs_release.historical_properties o
WHERE NOT EXISTS (
    SELECT 1 FROM mofs.entries e WHERE e.entity_id=o.entity_id
      AND e.source='arc' AND e.native_key LIKE 'DB0-m29\_%'
)
UNION ALL SELECT * FROM mofs_release.boyd_observations;
COMMENT ON VIEW mofs_release.properties IS
'Normalized properties on original subjects, including the reviewed Boyd header interpretation. A null framework_id denotes a retained unlinked observation. Other fields remain in reported_fields. Historical ARC m29 observations are excluded from this current-use view.';

CREATE INDEX IF NOT EXISTS retained_links_subject ON mofs_reported.links(source,subject_id);
CREATE INDEX IF NOT EXISTS retained_curves_adsorbent ON mofs_reported.nist_curves(adsorbent_key);
CREATE INDEX IF NOT EXISTS retained_park_product ON mofs_reported.park(product_id);
CREATE INDEX IF NOT EXISTS retained_arc_structure ON mofs_reported.arc_membership(structure_key);
ANALYZE mofs_reported.park;
ANALYZE mofs_reported.nist_curves;
ANALYZE mofs_reported.links;
ANALYZE mofs_reported.arc_membership;
