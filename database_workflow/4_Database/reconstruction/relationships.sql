-- Additional relationships never change material IDs or observation ownership.
CREATE SCHEMA mofs_links;
CREATE TABLE mofs_links.build_info(key text PRIMARY KEY, value text NOT NULL);
CREATE TABLE mofs_links.campaigns(campaign_id text PRIMARY KEY, metadata jsonb NOT NULL);
CREATE TABLE mofs_links.structure_bindings(
 representation_id text PRIMARY KEY REFERENCES mofs.representations(representation_id),
 mof_id bigint NOT NULL REFERENCES mofs.mofs(mof_id),
 material_key text NOT NULL,
 coordinate_sha256 text NOT NULL CHECK (coordinate_sha256 ~ '^[0-9a-f]{64}$'),
 source_sha256 text,
 quality text NOT NULL, hydrogen_policy text NOT NULL
);
CREATE TABLE mofs_links.assertions(
 assertion_id text PRIMARY KEY,
 campaign_id text NOT NULL REFERENCES mofs_links.campaigns,
 proposal_key text NOT NULL,
 left_representation text REFERENCES mofs_links.structure_bindings,
 right_representation text REFERENCES mofs_links.structure_bindings,
 relation text NOT NULL,
 status text NOT NULL CHECK (status IN ('supported','candidate','conflict','unresolved')),
 direction text NOT NULL CHECK (direction IN ('symmetric','left_to_right','unspecified')),
 previously_related boolean NOT NULL,
 qualification text NOT NULL,
 evidence jsonb NOT NULL,
 CHECK (status <> 'supported' OR (left_representation IS NOT NULL AND right_representation IS NOT NULL)),
 CHECK (relation <> 'provider_calculation_input_output' OR direction='left_to_right'),
 CHECK (relation <> 'provider_refcode_chemical_conflict' OR status='conflict'),
 CHECK (status <> 'supported' OR relation IN
  ('same_observed_element_coordinates','compatible_framework_and_geometry',
   'same_chemical_periodic_network','coordinate_subset_preparation_relation',
   'provider_calculation_input_output'))
);
CREATE INDEX ON mofs_links.assertions(left_representation);
CREATE INDEX ON mofs_links.assertions(right_representation);
CREATE INDEX ON mofs_links.structure_bindings(mof_id);
CREATE VIEW mofs_links.supported_links AS
 SELECT a.*, l.mof_id AS left_mof_id, r.mof_id AS right_mof_id
 FROM mofs_links.assertions a
 JOIN mofs_links.structure_bindings l ON l.representation_id=a.left_representation
 JOIN mofs_links.structure_bindings r ON r.representation_id=a.right_representation
 WHERE a.status='supported';
-- Input -> output direction is preserved. Symmetric relationships are not ancestry.
CREATE VIEW mofs_links.material_relationships AS
 SELECT left_mof_id,right_mof_id,relation,direction,count(*) AS evidence_count
 FROM mofs_links.supported_links GROUP BY 1,2,3,4;
CREATE VIEW mofs_links.new_material_pairs AS
 SELECT least(left_mof_id,right_mof_id) AS left_mof_id,
        greatest(left_mof_id,right_mof_id) AS right_mof_id,
        array_agg(DISTINCT relation ORDER BY relation) AS relations
 FROM mofs_links.supported_links
 WHERE left_mof_id<>right_mof_id AND NOT previously_related
 GROUP BY 1,2;
COMMENT ON VIEW mofs_links.supported_links IS
 'Relationship-specific evidence; not an identity partition, transitive equivalence or permission to transfer properties.';
COMMENT ON VIEW mofs_links.new_material_pairs IS
 'Additional supported pairs relative to the frozen campaign baseline, not additional unique MOFs.';
