-- Stable core interface for source-based Framework builds.
-- Provider-specific legacy views are not emulated with empty placeholder tables.
CREATE SCHEMA mofs_release;
CREATE VIEW mofs_release.frameworks AS
SELECT framework_id FROM mofs.frameworks;
CREATE VIEW mofs_release.structures AS SELECT * FROM mofs.representations;
CREATE VIEW mofs_release.reported_records AS SELECT * FROM mofs.records;
CREATE VIEW mofs_release.properties AS
SELECT observation_id AS observation_key, framework_id, framework_count,
       entity_id, property, value, unit, method, assignment_scope,
       field, status, context_json AS context, raw_json, raw_unit, rule_id
FROM mofs.observations;
CREATE VIEW mofs_release.property_framework_links AS
SELECT * FROM mofs.observation_framework_links;
CREATE VIEW mofs_release.source_framework_links AS
SELECT * FROM mofs.subject_framework_links;
CREATE VIEW mofs_release.procedures AS SELECT * FROM mofs.procedures;
CREATE VIEW mofs_release.isotherms AS SELECT * FROM mofs.isotherms;
CREATE VIEW mofs_release.fragments AS SELECT * FROM mofs.chemistry_assertions;
CREATE VIEW mofs_release.topologies AS SELECT * FROM mofs.topology_assertions;
CREATE VIEW mofs_release.coverage AS SELECT * FROM mofs.coverage;

DO $$ BEGIN
 IF (SELECT count(*) FROM mofs.observations) <>
    (SELECT count(*) FROM mofs_network.observations)
 THEN RAISE EXCEPTION 'Observation projection lost or multiplied rows'; END IF;
 IF (SELECT count(*) FROM mofs.representations) <>
    (SELECT count(*) FROM mofs_network.entities WHERE kind='structure')
 THEN RAISE EXCEPTION 'Structure projection lost or multiplied rows'; END IF;
END $$;

-- Expand uncertain references only when requested; never use these for identity.
CREATE VIEW mofs.candidate_reference_targets AS
SELECT l.source AS claim_node,l.relation,l.target AS target_node,
       l.evidence->'context' AS context,l.evidence->'target_declaration' AS target_declaration
FROM mofs_network.links l
WHERE l.status='candidate'
 AND l.relation IN ('reported_in_publication','measured_for_adsorbent')
UNION ALL
SELECT l.source,l.evidence->>'relation',member.source,
       l.evidence->'context',jsonb_build_object(
          'dataset',e.dataset,'kind',e.kind,'id',e.source_id,
          'endpoint_role','identifier_evidence','representation_role',NULL)
FROM mofs_network.links l
JOIN mofs_network.links member ON member.target=l.target
 AND member.relation='shares_comparison_key'
JOIN mofs_network.entities e ON e.id=member.source
WHERE l.relation='candidate_reference_group' AND l.status='candidate'
 AND e.kind='record' AND e.id<>l.evidence->>'source_record'
 AND (l.evidence->>'target_dataset' IS NULL
      OR e.dataset=l.evidence->>'target_dataset');
