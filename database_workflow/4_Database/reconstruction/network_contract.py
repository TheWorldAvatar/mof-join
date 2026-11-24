"""Allow only reconstruction pointers, linking decisions and our analysis results."""

CALCULATED_METHODS = (
    "refinement-v1:pymatgen; recipe=de403200ecd1",
    "stage07:pymatgen source CIF",
    "refinement-v1:Zeo++ -ha -res; recipe=de403200ecd1",
    "stage07:Zeo++ -ha -res; built-in radii",
    "pymatgen; source CIF as parsed",
    "Zeo++ -ha -res; built-in radii",
    "stage07:CCDC validated ASU",
)
CALCULATED = "method IN (" + ",".join("'" + m + "'" for m in CALCULATED_METHODS) + ")"
FRAGMENT_COMMIT = "36873683083c7bc62c1da2062df2833adc35b48a"
POLICY_VERSION = 2
POLICY = "links_and_local_analysis_only"


def digest_expression(expression):
    """Retain a verification hash, never the original field contents."""
    return f"encode(sha256(convert_to(({expression})::text,'UTF8')),'hex')"


def select(table, columns, where=None, expected=False):
    """Build a projection, optionally hashing the complete original row."""
    query = "SELECT " + columns
    if expected:
        query += "," + digest_expression("row_to_json(t)") + " AS expected_row_sha256"
    query += " FROM " + table + " t"
    if where:
        query += " WHERE " + where
    return query


EXPORTS, FIELDS = {}, {}


def register(name, table, fields, derived=None, expected=True, where=None):
    """Declare every permitted output field explicitly; new columns stay excluded."""
    names = fields.split(",") if fields else []
    expressions = list(names)
    for alias, expression in (derived or {}).items():
        names.append(alias)
        expressions.append(expression + " AS " + alias)
    EXPORTS[name] = select(table, ",".join(expressions), where, expected)
    FIELDS[name] = frozenset(names + (["expected_row_sha256"] if expected else []))


RECOVERY = f"""CASE WHEN {CALCULATED} THEN 'local_analysis_cache'
 WHEN method='within_row_density_ratios_v1' THEN 'derive_density_from_source'
 WHEN method='stage07:CCDC API cell metadata' THEN 'derive_volume_from_source_lattice'
 WHEN record_id IS NOT NULL AND field IS NOT NULL AND field<>'@added'
 THEN 'source_field_pointer'
 WHEN record_id IS NOT NULL AND context_json::jsonb ? 'field'
 THEN 'context_field_pointer' ELSE 'needs_recipe' END"""

# These are schema/recipe labels and pointers, not source observation values.
OBSERVATION_COLUMNS = (
    "observation_id,framework_id,entity_id,representation_id,record_id,property,"
    "unit,method,assignment_scope,origin,field,status,rule_id"
)
OBSERVATION_POINTERS = {
    "effective_field": "CASE WHEN field='@added' THEN context_json::jsonb->>'field' "
    "ELSE field END",
    "context_sha256": digest_expression("context_json"),
}

register(
    "frameworks",
    "mofs.frameworks",
    "framework_id,grouping_key,representations,"
    "experimental_coordinates,computed_coordinates,experimental_ancestry,"
    "hypothetical_ancestry,modified_model_ancestry",
)
register("entries", "mofs.entries", "entity_id,source,native_key,entity_type,scope")
register(
    "accepted_entries",
    "mofs.accepted_entries",
    "entity_id,framework_id,assignment_scope",
)
register(
    "entry_links",
    "mofs.entry_links",
    "entity_id,framework_id,route,scope,original_candidate_materials",
)
register(
    "source_tables", "mofs.source_tables", "id,artifact_id,source,locator,format,role"
)
register(
    "source_records",
    "mofs.records",
    "id,table_id,ordinal,locator,content_sha256,blank",
    expected=False,
)
register(
    "reported_record_bindings",
    "mofs_reported.rows",
    "dataset,row_id,table_id,ordinal,locator,content_sha256,blank,base_record_id",
    expected=False,
)
register(
    "reported_tables", "mofs_reported.tables", "table_id,dataset,artifact,locator,role"
)
register(
    "record_links",
    "mofs.record_links",
    "record_id,entity_id,source_table_id",
    {"evidence_sha256": digest_expression("evidence")},
)
register(
    "representations",
    "mofs.representations",
    "representation_id,framework_id,grouping_key,chemical_group,quality,hydrogen_policy,"
    "dimension_status,source_sha256,raw_locator",
    {"coordinate_payload_sha256": "encode(sha256(coordinate_payload),'hex')"},
    expected=False,
)
register(
    "structure_files",
    "mofs.structure_files",
    "structure_id,stage05_member_id,source,artifact_id,artifact_path,locator,sha256,"
    "native_key,representation_status,representation_id",
)
register(
    "representation_provenance",
    "mofs.representation_provenance",
    "representation_id,source,source_key,material_origin,representation_origin",
    {"evidence_sha256": digest_expression("evidence")},
)
register(
    "identifiers",
    "mofs.identifiers",
    "framework_id,kind",
    {"key_sha256": digest_expression("key")},
)
register(
    "names",
    "mofs.names",
    "framework_id,name_id",
    {
        "label_sha256": digest_expression("label"),
        "normalized_sha256": digest_expression("normalized"),
    },
)
register(
    "observation_bindings",
    "mofs.observations",
    OBSERVATION_COLUMNS,
    {**OBSERVATION_POINTERS, "recovery_route": RECOVERY},
)
register(
    "calculated_observations",
    "mofs.observations",
    OBSERVATION_COLUMNS + ",value",
    {
        "recipe_id": "context_json::jsonb->>'recipe_id'",
        "run_id": "context_json::jsonb->>'run_id'",
        "input_sha256": "context_json::jsonb->>'sha256'",
        "context_sha256": digest_expression("context_json"),
    },
    where=CALCULATED,
)
register(
    "property_definitions",
    "mofs.property_definitions",
    "property,canonical_unit,semantic_status,context_requirements",
)
register("method_definitions", "mofs.method_definitions", "method,status")
register("rules", "mofs.rules", "id,description")
register(
    "observation_decisions",
    "mofs_clean.observation_decisions",
    "observation_id,action,canonical_observation_id,rule_id",
    {"evidence_sha256": digest_expression("evidence")},
)
register("acceptance_rules", "mofs_clean.rules", "rule_id,description")
register(
    "chemistry_bindings",
    "mofs.chemistry_assertions",
    "assertion_id,entity_id,record_id,release_id,namespace,status,source_field,ordinal",
    {"evidence_sha256": digest_expression("evidence_json")},
)
register(
    "label_bindings",
    "mofs.framework_labels",
    "entity_id,property,record_id",
    {
        "source_field": "context_json::jsonb->>'field'",
        "context_sha256": digest_expression("context_json"),
    },
)
register(
    "isotherm_bindings",
    "mofs.isotherms",
    "id,record_id,ordinal,external_id,status",
    {"context_sha256": digest_expression("context_json")},
)
register(
    "point_bindings",
    "mofs.adsorption_points",
    "isotherm_id,point_index,component_index,status",
)
register("curve_links", "mofs.curve_links", "isotherm_id,framework_id,route")
register(
    "procedure_bindings",
    "mofs.procedures",
    "record_id,status",
    {"context_sha256": digest_expression("context_json")},
)
register("procedure_links", "mofs.procedure_links", "procedure_id,framework_id,scope")

# Link classifications remain explicit. Raw evidence is hashed; comparison results
# are retained separately with a closed list of calculated metrics.
STRUCTURE_METRICS = (
    "status",
    "strict",
    "relaxed",
    "policy",
    "timeout_seconds",
    "left_heavy_atoms",
    "right_heavy_atoms",
    "volume_ratio",
    "same_reduced_heavy_composition",
    "strict_rms",
    "relaxed_rms",
    "seconds",
    "strict_backbone",
    "aligned_network",
    "left_status",
    "right_status",
    "left_removed",
    "right_removed",
    "left_periodic_ranks",
    "right_periodic_ranks",
)
COMPARISON_METRICS = (
    "volumes",
    "cell_volumes",
    "atom_counts",
    "inventories",
    "input_quality",
    "automatic_merge",
    "comparison_scope",
    "same_reduced_composition",
)
GEOMETRY_METRICS = (
    "match",
    "forward",
    "reverse",
    "maximum_threshold",
    "maximum_within_stol",
)


def json_projection(expression, keys):
    """Select known JSON keys; never carry an unrestricted context object."""
    return (
        "jsonb_strip_nulls(jsonb_build_object("
        + ",".join("'" + key + "',(" + expression + ")->'" + key + "'" for key in keys)
        + "))"
    )


comparison = "evidence::jsonb->'comparison'"
metrics = json_projection(comparison, COMPARISON_METRICS)
for geometry in (
    "geometry",
    "strict_geometry",
    "coordinate_containment",
    "geometry_without_supercell",
):
    metrics += (
        " || jsonb_build_object('"
        + geometry
        + "',"
        + json_projection("(" + comparison + ")->'" + geometry + "'", GEOMETRY_METRICS)
        + ")"
    )
# Retain the graph-match verdict and algorithm, not arbitrary nested proof payloads.
metrics += (
    " || jsonb_build_object('network',"
    + json_projection(
        "(" + comparison + ")->'network'",
        ("match", "status", "search", "mappings_attempted"),
    )
    + ")"
)
register(
    "structural_relationships",
    "mofs.structural_relationships",
    "left_representation,right_representation,relation",
    {
        "analysis_metrics": json_projection("evidence_json::jsonb", STRUCTURE_METRICS),
        "evidence_sha256": digest_expression("evidence_json"),
    },
)
register(
    "structural_assertions",
    "mofs_links.assertions",
    "assertion_id,campaign_id,proposal_key,left_representation,right_representation,"
    "relation,status,direction,previously_related,qualification",
    {"analysis_metrics": metrics, "evidence_sha256": digest_expression("evidence")},
)
register(
    "structural_campaigns",
    "mofs_links.campaigns",
    "campaign_id",
    {"metadata_sha256": digest_expression("metadata")},
)
register(
    "structural_bindings",
    "mofs_links.structure_bindings",
    "representation_id,framework_id,grouping_key,coordinate_sha256,source_sha256,quality,hydrogen_policy",
)
register(
    "framework_relationships",
    "mofs_links.material_relationships",
    "left_framework_id,right_framework_id,relation,direction,evidence_count",
)
register(
    "reference_claims",
    "mofs_reported.links",
    "source,subject_id,target_refcode,target_scope,relation,confidence,method",
    {"evidence_sha256": digest_expression("evidence")},
)
register(
    "reference_framework_links",
    "mofs_release.reference_frameworks",
    "source,subject_id,target_refcode,target_scope,relation,confidence,method,framework_id,matched_identifier",
)
register(
    "csd_source_files",
    "mofs_reported.csd_models",
    "refcode,artifact,member,sha256",
    expected=False,
)

FRAGMENT_FIELDS = (
    "cat",
    "mofid",
    "mofkey",
    "smiles",
    "topology",
    "smiles_nodes",
    "smiles_linkers",
)
register(
    "fragment_runs",
    "mofs_recovered.fragment_runs",
    "group_id,framework_id,source,source_sha256,mofid_status,attachment,evidence_sha256,"
    "derived_cif_sha256,method_commit,input_recipe",
    {
        "calculated_identifiers": json_projection(
            "identifiers_json::jsonb", FRAGMENT_FIELDS
        )
    },
    where="method_commit='" + FRAGMENT_COMMIT + "'",
)
register(
    "fragment_outputs",
    "mofs_recovered.fragment_outputs",
    "group_id,role,ordinal,raw_smiles,parses,sanitizes,placeholder,contains_carbon,canonical_smiles,accepted",
    where="EXISTS (SELECT 1 FROM mofs_recovered.fragment_runs r "
    "WHERE r.group_id=t.group_id AND r.method_commit='" + FRAGMENT_COMMIT + "')",
)
register(
    "recovered_pore_bindings",
    "mofs_recovered.pore_observations",
    "assertion_id,refcode,framework_id,property,source_field,unit,method",
    {
        "input_sha256": "context::jsonb->>'inputs_sha256'",
        "context_sha256": digest_expression("context"),
    },
)
register("source_releases", "mofs.source_releases", "release_id,source,snapshot")
register(
    "source_table_releases", "mofs.source_table_releases", "table_id,release_id,locator"
)
register("excluded_frameworks", "mofs.excluded_frameworks", "grouping_key,reason")
register(
    "excluded_representations",
    "mofs.excluded_representations",
    "representation_id,grouping_key,reason",
)
register(
    "observation_exclusions", "mofs.observation_exclusions", "source,property,reason"
)
register(
    "arc_membership",
    "mofs_clean.arc_membership",
    "entity_id,record_id,source_ordinal,framework_id",
)
register(
    "review_cases",
    "mofs_clean.review_cases",
    "case_id,category,entity_id,framework_id",
    {
        "candidate_sha256": digest_expression("candidate"),
        "evidence_sha256": digest_expression("evidence"),
    },
)
register(
    "arc_conditions",
    "mofs_context.arc_conditions",
    "source_file",
    {"rule_id": "'arc_conditions_v1'"},
)
register(
    "core_observation_bindings",
    "mofs_context.core_observations",
    OBSERVATION_COLUMNS,
    OBSERVATION_POINTERS,
)
register(
    "area_decisions",
    "mofs_quality.area_decisions",
    "entity_id,framework_id,representation_id,record_id,kind,area_field,g_field,v_field,decision",
)
register(
    "coordinate_equivalences",
    "mofs_quality.coordinate_equivalences",
    "left_representation,right_representation,left_framework_id,right_framework_id,"
    "payload_sha256,relation,hydrogen_incomplete,automatic_material_merge",
)
register(
    "entry_representation_candidates",
    "mofs_quality.entry_representation_candidates",
    "entity_id,candidates,single_candidate",
)
register(
    "observation_override_bindings",
    "mofs_quality.observation_overrides",
    OBSERVATION_COLUMNS + ",original_field,decision",
    OBSERVATION_POINTERS,
)
register(
    "point_override_bindings",
    "mofs_quality.point_overrides",
    "isotherm_id,point_index,component_index,status,conversion_factor",
)
register(
    "withheld_observations",
    "mofs_quality.withheld_observations",
    "observation_id,reason",
)
register(
    "csd_calculation_bindings",
    "mofs_recovered.csd_entries",
    "refcode,framework_id,status,attachment_ready",
)
register("source_imports", "mofs_source_data.imports", "source,sha256")

RECOVERY_SUMMARY = (
    "SELECT recovery_route,count(*) AS observations FROM (SELECT "
    + RECOVERY
    + " AS recovery_route FROM mofs.observations) x GROUP BY recovery_route"
)
