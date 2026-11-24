--
-- PostgreSQL database dump
--


-- Dumped from database version 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1)
-- Dumped by pg_dump version 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: mofs; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA mofs;


--
-- Name: mofs_clean; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA mofs_clean;


--
-- Name: mofs_context; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA mofs_context;


--
-- Name: mofs_links; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA mofs_links;


--
-- Name: mofs_quality; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA mofs_quality;


--
-- Name: mofs_recovered; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA mofs_recovered;


--
-- Name: mofs_release; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA mofs_release;


--
-- Name: mofs_reported; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA mofs_reported;


--
-- Name: mofs_source_data; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA mofs_source_data;


--
-- Name: finite_number(text); Type: FUNCTION; Schema: mofs_context; Owner: -
--

CREATE FUNCTION mofs_context.finite_number(v text) RETURNS double precision
    LANGUAGE sql IMMUTABLE
    AS $_$
 SELECT CASE WHEN v ~ '^[-+]?[0-9]*\.?[0-9]+([eE][-+]?[0-9]+)?$' THEN v::double precision END
$_$;


--
-- Name: area_mapping(double precision, double precision, double precision, double precision, double precision, double precision); Type: FUNCTION; Schema: mofs_quality; Owner: -
--

CREATE FUNCTION mofs_quality.area_mapping(area double precision, g double precision, v double precision, volume double precision, rho double precision, coordinate_rho double precision) RETURNS text
    LANGUAGE sql IMMUTABLE
    AS $$
 SELECT CASE
 WHEN area=0 AND g=0 AND v=0 THEN 'zero_invariant'
 WHEN area IS NULL OR g IS NULL OR v IS NULL OR volume IS NULL OR rho IS NULL OR coordinate_rho IS NULL
 OR area<=0 OR g<=0 OR v<=0 OR volume<=0 OR rho<=0 OR coordinate_rho<=0
 OR greatest(area,g,v,volume,rho,coordinate_rho) IN ('Infinity'::float8,'NaN'::float8)
 OR abs(rho-coordinate_rho)>.01*abs(coordinate_rho) THEN 'unresolved'
 WHEN abs(v-area*10000/volume)<=.01*abs(area*10000/volume) AND abs(g-area*10000/volume/rho)<=.01*abs(area*10000/volume/rho)
 THEN CASE WHEN abs(g-area*10000/volume)<=.01*abs(area*10000/volume) AND abs(v-area*10000/volume/rho)<=.01*abs(area*10000/volume/rho) THEN 'both_consistent_declared_retained' ELSE 'declared_consistent' END
 WHEN abs(g-area*10000/volume)<=.01*abs(area*10000/volume) AND abs(v-area*10000/volume/rho)<=.01*abs(area*10000/volume/rho) THEN 'reversed_consistent'
 ELSE 'unresolved' END
$$;


--
-- Name: finite_number(text); Type: FUNCTION; Schema: mofs_reported; Owner: -
--

CREATE FUNCTION mofs_reported.finite_number(value text) RETURNS double precision
    LANGUAGE plpgsql IMMUTABLE STRICT
    AS $$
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


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: accepted_entries; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.accepted_entries (
    entity_id text NOT NULL,
    framework_id bigint,
    assignment_scope text
);


--
-- Name: adsorption_points; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.adsorption_points (
    isotherm_id bigint,
    point_index bigint,
    component_index bigint,
    species_key text,
    pressure_raw double precision,
    pressure_pa double precision,
    uptake_raw double precision,
    uptake_mmol_g double precision,
    composition double precision,
    status text,
    raw_json text
);


--
-- Name: chemistry_assertions; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.chemistry_assertions (
    assertion_id text,
    entity_id text,
    record_id bigint,
    release_id text,
    namespace text,
    value text,
    status text,
    source_field text,
    ordinal bigint,
    evidence_json text
);


--
-- Name: core2025_field_issues; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.core2025_field_issues (
    entity_id text,
    field text,
    reason text,
    raw_json text
);


--
-- Name: core2025_import_audit; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.core2025_import_audit (
    source_key text NOT NULL,
    origin text,
    subset text,
    record_id bigint,
    structure_sha256 text,
    parse_status text,
    decision text,
    framework_id bigint,
    representation_id text,
    refcode text,
    evidence_json text
);


--
-- Name: curve_links; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.curve_links (
    isotherm_id bigint NOT NULL,
    framework_id bigint NOT NULL,
    route text NOT NULL
);


--
-- Name: element_presence; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.element_presence (
    framework_id bigint,
    representation_id text NOT NULL,
    element text NOT NULL,
    atom_count bigint
);


--
-- Name: entries; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.entries (
    entity_id text,
    source text,
    native_key text,
    display_name text,
    entity_type text,
    scope text,
    record_count bigint
);


--
-- Name: entry_links; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.entry_links (
    entity_id text NOT NULL,
    framework_id bigint NOT NULL,
    route text NOT NULL,
    scope text NOT NULL,
    original_candidate_materials bigint
);


--
-- Name: excluded_frameworks; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.excluded_frameworks (
    grouping_key text NOT NULL,
    reason text
);


--
-- Name: excluded_representations; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.excluded_representations (
    representation_id text NOT NULL,
    grouping_key text,
    reason text
);


--
-- Name: framework_labels; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.framework_labels (
    entity_id text,
    property text,
    value text,
    record_id bigint,
    context_json text
);


--
-- Name: frameworks; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.frameworks (
    framework_id bigint NOT NULL,
    grouping_key text NOT NULL,
    representations bigint,
    experimental_coordinates bigint,
    computed_coordinates bigint,
    experimental_ancestry bigint,
    hypothetical_ancestry bigint,
    modified_model_ancestry bigint
);


--
-- Name: identifiers; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.identifiers (
    framework_id bigint NOT NULL,
    key text NOT NULL,
    kind text
);


--
-- Name: isotherms; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.isotherms (
    id bigint,
    record_id bigint,
    ordinal bigint,
    external_id text,
    temperature_k double precision,
    pressure_unit text,
    uptake_unit text,
    basis text,
    raw_category text,
    method text,
    adsorbates_json text,
    context_json text,
    status text
);


--
-- Name: method_definitions; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.method_definitions (
    method text,
    status text
);


--
-- Name: names; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.names (
    framework_id bigint NOT NULL,
    name_id text NOT NULL,
    label text,
    normalized text
);


--
-- Name: observation_exclusions; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.observation_exclusions (
    source text,
    property text,
    reason text,
    observations text
);


--
-- Name: observations; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.observations (
    observation_id bigint NOT NULL,
    framework_id bigint,
    entity_id text,
    representation_id text,
    record_id bigint,
    property text,
    value double precision,
    unit text,
    method text,
    assignment_scope text,
    origin text,
    field text,
    raw_json text,
    raw_unit text,
    status text,
    context_json text,
    rule_id text
);


--
-- Name: prior_structural_relationships; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.prior_structural_relationships (
    left_group text,
    right_group text,
    relation text,
    inside_partition bigint
);


--
-- Name: procedure_links; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.procedure_links (
    procedure_id bigint NOT NULL,
    framework_id bigint NOT NULL,
    scope text NOT NULL
);


--
-- Name: procedures; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.procedures (
    record_id bigint,
    temperature_k double precision,
    duration_h double precision,
    yield_percent double precision,
    status text,
    context_json text
);


--
-- Name: property_definitions; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.property_definitions (
    property text,
    canonical_unit text,
    semantic_status text,
    context_requirements text
);


--
-- Name: record_links; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.record_links (
    record_id bigint,
    entity_id text,
    source_table_id bigint,
    evidence text
);


--
-- Name: records; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.records (
    id bigint,
    table_id bigint,
    ordinal bigint,
    locator text,
    payload_json text,
    content_sha256 text,
    blank bigint
);


--
-- Name: representation_provenance; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.representation_provenance (
    representation_id text,
    source text,
    source_key text,
    material_origin text,
    representation_origin text,
    evidence text
);


--
-- Name: representations; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.representations (
    representation_id text NOT NULL,
    grouping_key text,
    framework_id bigint,
    chemical_group text,
    quality text,
    hydrogen_policy text,
    dimension_status text,
    source_sha256 text,
    sites bigint,
    composition_json text,
    volume_a3 double precision,
    density_g_cm3 double precision,
    coordinate_payload bytea,
    raw_locator text
);


--
-- Name: rules; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.rules (
    id text,
    description text
);


--
-- Name: source_policies; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.source_policies (
    source text,
    scope text,
    redistribution_status text,
    notes text
);


--
-- Name: source_releases; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.source_releases (
    release_id text,
    source text,
    snapshot text,
    artifact_manifest_json text,
    redistribution_status text
);


--
-- Name: source_table_releases; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.source_table_releases (
    table_id bigint,
    release_id text,
    locator text
);


--
-- Name: source_tables; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.source_tables (
    id bigint,
    artifact_id bigint,
    source text,
    locator text,
    format text,
    headers_json text,
    role text,
    row_count bigint,
    blank_count bigint,
    status text
);


--
-- Name: structural_relationships; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.structural_relationships (
    left_representation text,
    right_representation text,
    relation text,
    evidence_json text
);


--
-- Name: structure_files; Type: TABLE; Schema: mofs; Owner: -
--

CREATE TABLE mofs.structure_files (
    structure_id text,
    stage05_member_id bigint,
    source text,
    artifact_id bigint,
    artifact_path text,
    locator text,
    sha256 text,
    native_key text,
    representation_status text,
    representation_id text
);


--
-- Name: v_material_sources; Type: VIEW; Schema: mofs; Owner: -
--

CREATE VIEW mofs.v_material_sources AS
 SELECT DISTINCT l.framework_id,
    e.source
   FROM (mofs.entry_links l
     JOIN mofs.entries e USING (entity_id));


--
-- Name: v_normalized_adsorption; Type: VIEW; Schema: mofs; Owner: -
--

CREATE VIEW mofs.v_normalized_adsorption AS
 SELECT l.framework_id,
    p.isotherm_id,
    p.point_index,
    p.component_index,
    p.species_key,
    p.pressure_raw,
    p.pressure_pa,
    p.uptake_raw,
    p.uptake_mmol_g,
    p.composition,
    p.status,
    p.raw_json,
    i.temperature_k,
    i.method,
    i.adsorbates_json,
    i.context_json
   FROM ((mofs.adsorption_points p
     JOIN mofs.isotherms i ON ((i.id = p.isotherm_id)))
     JOIN ( SELECT DISTINCT curve_links.isotherm_id,
            curve_links.framework_id
           FROM mofs.curve_links) l USING (isotherm_id))
  WHERE ((p.pressure_pa IS NOT NULL) AND (p.uptake_mmol_g IS NOT NULL));


--
-- Name: observation_decisions; Type: TABLE; Schema: mofs_clean; Owner: -
--

CREATE TABLE mofs_clean.observation_decisions (
    observation_id bigint NOT NULL,
    action text NOT NULL,
    canonical_observation_id bigint,
    rule_id text NOT NULL,
    evidence jsonb NOT NULL,
    CONSTRAINT observation_decisions_action_check CHECK ((action = ANY (ARRAY['exclude'::text, 'source_copy'::text]))),
    CONSTRAINT observation_decisions_check CHECK (((action = 'source_copy'::text) = (canonical_observation_id IS NOT NULL))),
    CONSTRAINT observation_decisions_check1 CHECK ((observation_id IS DISTINCT FROM canonical_observation_id))
);


--
-- Name: observations; Type: VIEW; Schema: mofs_clean; Owner: -
--

CREATE VIEW mofs_clean.observations AS
 SELECT observation_id,
    framework_id,
    entity_id,
    representation_id,
    record_id,
    property,
    value,
    unit,
    method,
    assignment_scope,
    origin,
    field,
    raw_json,
    raw_unit,
    status,
    context_json,
    rule_id
   FROM mofs.observations o
  WHERE (NOT (EXISTS ( SELECT 1
           FROM mofs_clean.observation_decisions d
          WHERE (d.observation_id = o.observation_id))));


--
-- Name: core_observations; Type: TABLE; Schema: mofs_context; Owner: -
--

CREATE TABLE mofs_context.core_observations (
    observation_id bigint NOT NULL,
    framework_id bigint,
    entity_id text,
    representation_id text,
    record_id bigint,
    property text,
    value double precision,
    unit text,
    method text,
    assignment_scope text,
    origin text,
    field text,
    raw_json text,
    raw_unit text,
    status text,
    context_json text,
    rule_id text
);


--
-- Name: observation_overrides; Type: TABLE; Schema: mofs_quality; Owner: -
--

CREATE TABLE mofs_quality.observation_overrides (
    observation_id bigint NOT NULL,
    framework_id bigint,
    entity_id text,
    representation_id text,
    record_id bigint,
    property text,
    value double precision,
    unit text,
    method text,
    assignment_scope text,
    origin text,
    field text,
    raw_json text,
    raw_unit text,
    status text,
    context_json text,
    rule_id text,
    original_value double precision,
    original_field text,
    decision text
);


--
-- Name: withheld_observations; Type: TABLE; Schema: mofs_quality; Owner: -
--

CREATE TABLE mofs_quality.withheld_observations (
    observation_id bigint NOT NULL,
    reason text
);


--
-- Name: observations; Type: VIEW; Schema: mofs_context; Owner: -
--

CREATE VIEW mofs_context.observations AS
 SELECT o.observation_id,
    o.framework_id,
    o.entity_id,
    o.representation_id,
    o.record_id,
    o.property,
    COALESCE(f.value, o.value) AS value,
    o.unit,
    o.method,
    o.assignment_scope,
    o.origin,
    COALESCE(f.field, o.field) AS field,
    COALESCE(f.raw_json, o.raw_json) AS raw_json,
    o.raw_unit,
    COALESCE(f.status, o.status) AS status,
    COALESCE(f.context_json, o.context_json) AS context_json,
    COALESCE(f.rule_id, o.rule_id) AS rule_id
   FROM (mofs_clean.observations o
     LEFT JOIN mofs_quality.observation_overrides f USING (observation_id))
  WHERE (NOT (EXISTS ( SELECT 1
           FROM mofs_quality.withheld_observations w
          WHERE (w.observation_id = o.observation_id))))
UNION ALL
 SELECT core_observations.observation_id,
    core_observations.framework_id,
    core_observations.entity_id,
    core_observations.representation_id,
    core_observations.record_id,
    core_observations.property,
    core_observations.value,
    core_observations.unit,
    core_observations.method,
    core_observations.assignment_scope,
    core_observations.origin,
    core_observations.field,
    core_observations.raw_json,
    core_observations.raw_unit,
    core_observations.status,
    core_observations.context_json,
    core_observations.rule_id
   FROM mofs_context.core_observations;


--
-- Name: v_searchable_observations; Type: VIEW; Schema: mofs; Owner: -
--

CREATE VIEW mofs.v_searchable_observations AS
 SELECT o.observation_id,
    o.framework_id,
    o.entity_id,
    o.representation_id,
    o.record_id,
    o.property,
    o.value,
    o.unit,
    o.method,
    o.assignment_scope,
    o.origin,
    o.field,
    o.raw_json,
    o.raw_unit,
    o.status,
    o.context_json,
    o.rule_id,
    e.source,
    e.native_key
   FROM (mofs_context.observations o
     JOIN mofs.entries e USING (entity_id));


--
-- Name: v_unique_mofs; Type: VIEW; Schema: mofs; Owner: -
--

CREATE VIEW mofs.v_unique_mofs AS
 SELECT framework_id,
    grouping_key,
    representations,
    experimental_coordinates,
    computed_coordinates,
    experimental_ancestry,
    hypothetical_ancestry,
    modified_model_ancestry
   FROM mofs.frameworks m;


--
-- Name: adsorption; Type: VIEW; Schema: mofs_clean; Owner: -
--

CREATE VIEW mofs_clean.adsorption AS
 WITH a AS (
         SELECT o.observation_id,
            o.framework_id,
            o.entity_id,
            o.representation_id,
            o.record_id,
            o.property,
            o.value,
            o.unit,
            o.method,
            o.assignment_scope,
            o.origin,
            o.field,
            o.raw_json,
            o.raw_unit,
            o.status,
            o.context_json,
            o.rule_id,
            e.source,
            (o.context_json)::jsonb AS ctx
           FROM (mofs_clean.observations o
             JOIN mofs.entries e USING (entity_id))
          WHERE (o.property = 'adsorption_uptake'::text)
        )
 SELECT observation_id,
    framework_id,
    entity_id,
    representation_id,
    record_id,
    source,
    value,
    unit,
    method,
    assignment_scope,
    field,
    COALESCE((ctx ->> 'gas'::text),
        CASE
            WHEN ((source = 'arc'::text) AND ((ctx ->> 'gas_and_process_source'::text) = 'methane.csv'::text)) THEN 'CH4'::text
            ELSE NULL::text
        END, "substring"((ctx ->> 'gas_and_process_source'::text), '-([A-Za-z0-9]+)\.csv$'::text)) AS gas,
        CASE
            WHEN ((ctx ->> 'gas'::text) IS NOT NULL) THEN 'inherited_explicit_context'::text
            WHEN (source = 'arc'::text) THEN 'inferred_source_filename'::text
            ELSE 'unresolved'::text
        END AS gas_evidence,
        CASE
            WHEN ((ctx ->> 'mixture'::text) = ANY (ARRAY['true'::text, 'false'::text])) THEN ((ctx ->> 'mixture'::text))::boolean
            ELSE NULL::boolean
        END AS mixture,
    ((ctx ->> 'temperature_K'::text))::double precision AS temperature_k,
    ((ctx ->> 'pressure_Pa'::text))::double precision AS pressure_pa,
    COALESCE((ctx ->> 'pressure_role'::text), 'unspecified'::text) AS pressure_role,
        CASE
            WHEN ((source = 'boyd'::text) AND (field ~~ like_escape('excess\_%'::text, '\'::text))) THEN 'excess'::text
            WHEN ((source = 'boyd'::text) AND (field ~~ '%uptake%'::text)) THEN 'absolute'::text
            WHEN ((ctx ->> 'basis'::text) = ANY (ARRAY['absolute'::text, 'excess'::text])) THEN (ctx ->> 'basis'::text)
            ELSE 'unknown'::text
        END AS uptake_basis,
        CASE
            WHEN ((source = 'boyd'::text) AND (field !~~ like_escape('excess\_%'::text, '\'::text))) THEN 'inferred_provider_column_convention'::text
            WHEN ((ctx ->> 'basis'::text) = ANY (ARRAY['absolute'::text, 'excess'::text])) THEN 'inherited_explicit_context'::text
            ELSE 'unresolved'::text
        END AS basis_evidence,
        CASE
            WHEN ((source = 'boyd'::text) AND (field ~~ '%REPEAT_chg%'::text)) THEN 'REPEAT'::text
            WHEN (source = 'boyd'::text) THEN 'provider_default_unspecified'::text
            ELSE 'unspecified'::text
        END AS charge_model,
        CASE
            WHEN ((source = 'boyd'::text) AND (field ~~ '%REPEAT_chg%'::text)) THEN 'boyd:simulation:REPEAT'::text
            WHEN (source = 'boyd'::text) THEN 'boyd:simulation:provider_default_unspecified'::text
            ELSE ((((source || ':'::text) || COALESCE(method, 'unspecified'::text)) || ':'::text) || COALESCE((ctx ->> 'gas_and_process_source'::text), 'unspecified'::text))
        END AS calculation_key,
    ctx AS context
   FROM a;


--
-- Name: arc_membership; Type: TABLE; Schema: mofs_clean; Owner: -
--

CREATE TABLE mofs_clean.arc_membership (
    entity_id text NOT NULL,
    record_id bigint,
    source_ordinal bigint,
    framework_id bigint,
    provider_collection_member boolean,
    provider_subdatabase text,
    evidence text
);


--
-- Name: arc_material_membership; Type: VIEW; Schema: mofs_clean; Owner: -
--

CREATE VIEW mofs_clean.arc_material_membership AS
 SELECT framework_id,
    bool_or(provider_collection_member) AS has_selected_arc_entry,
    bool_or((NOT provider_collection_member)) AS has_nonselected_arc_entry,
    count(*) AS geometry_entries
   FROM mofs_clean.arc_membership
  GROUP BY framework_id;


--
-- Name: build_info; Type: TABLE; Schema: mofs_clean; Owner: -
--

CREATE TABLE mofs_clean.build_info (
    key text NOT NULL,
    value text NOT NULL
);


--
-- Name: core2019_topology; Type: TABLE; Schema: mofs_source_data; Owner: -
--

CREATE TABLE mofs_source_data.core2019_topology (
    row_no integer NOT NULL,
    filename text,
    ring_cutoff text,
    topology text,
    catenated_copies text,
    reported_refcode text
);


--
-- Name: core2019_topology_input; Type: VIEW; Schema: mofs_clean; Owner: -
--

CREATE VIEW mofs_clean.core2019_topology_input AS
 SELECT row_no,
    filename,
    ring_cutoff,
    topology,
    catenated_copies,
    reported_refcode
   FROM mofs_source_data.core2019_topology;


--
-- Name: core2019_topology_links; Type: VIEW; Schema: mofs_clean; Owner: -
--

CREATE VIEW mofs_clean.core2019_topology_links AS
 SELECT t.row_no,
    t.filename,
    t.ring_cutoff,
    t.topology,
    t.catenated_copies,
    t.reported_refcode,
    e.entity_id,
    a.framework_id,
        CASE
            WHEN (e.native_key = regexp_replace(t.filename, '\.cif$'::text, ''::text)) THEN 'exact_source_filename'::text
            ELSE 'older_cleaned_variant_filename'::text
        END AS link_rule,
    'source_variant_reference'::text AS assignment_scope
   FROM ((mofs_clean.core2019_topology_input t
     JOIN mofs.entries e ON (((e.source = 'core2019'::text) AND (regexp_replace(e.native_key, '_pacman$'::text, ''::text) = regexp_replace(t.filename, '\.cif$'::text, ''::text)))))
     JOIN mofs.accepted_entries a USING (entity_id));


--
-- Name: entries; Type: VIEW; Schema: mofs_clean; Owner: -
--

CREATE VIEW mofs_clean.entries AS
 SELECT e.entity_id,
    e.source,
    e.native_key,
    e.display_name,
    e.entity_type,
    e.scope,
    e.record_count,
    a.framework_id,
    a.assignment_scope,
    m.provider_collection_member AS arc_provider_collection_member
   FROM ((mofs.entries e
     LEFT JOIN mofs.accepted_entries a USING (entity_id))
     LEFT JOIN mofs_clean.arc_membership m USING (entity_id));


--
-- Name: frameworks; Type: VIEW; Schema: mofs_clean; Owner: -
--

CREATE VIEW mofs_clean.frameworks AS
 SELECT framework_id,
    grouping_key,
    representations,
    experimental_coordinates,
    computed_coordinates,
    experimental_ancestry,
    hypothetical_ancestry,
    modified_model_ancestry
   FROM mofs.frameworks;


--
-- Name: names; Type: VIEW; Schema: mofs_clean; Owner: -
--

CREATE VIEW mofs_clean.names AS
 SELECT framework_id,
    name_id,
    label,
    normalized
   FROM mofs.names;


--
-- Name: review_cases; Type: TABLE; Schema: mofs_clean; Owner: -
--

CREATE TABLE mofs_clean.review_cases (
    case_id text NOT NULL,
    category text,
    entity_id text,
    framework_id bigint,
    candidate text,
    evidence jsonb
);


--
-- Name: rules; Type: TABLE; Schema: mofs_clean; Owner: -
--

CREATE TABLE mofs_clean.rules (
    rule_id text NOT NULL,
    description text NOT NULL
);


--
-- Name: topology_assertions; Type: VIEW; Schema: mofs_clean; Owner: -
--

CREATE VIEW mofs_clean.topology_assertions AS
 SELECT c.assertion_id,
    a.framework_id,
    c.entity_id,
    e.source,
    c.value AS topology,
    ((((e.source || ':'::text) || c.namespace) || ':'::text) || COALESCE(c.source_field, 'unspecified'::text)) AS method_key,
    c.source_field,
    c.status,
    'source_entry_reference'::text AS assignment_scope,
    false AS method_complete,
    ((c.status !~~ '%failure%'::text) AND (lower(TRIM(BOTH FROM c.value)) <> ALL (ARRAY[''::text, 'none'::text, 'null'::text, 'unknown'::text, 'error'::text, 'na'::text, 'n/a'::text, '*'::text]))) AS is_answerable,
    jsonb_build_object('namespace', c.namespace, 'source_evidence', c.evidence_json, 'method_warning', 'provider method/version not fully specified') AS context
   FROM ((mofs.chemistry_assertions c
     JOIN mofs.accepted_entries a USING (entity_id))
     JOIN mofs.entries e USING (entity_id))
  WHERE (c.namespace ~~ 'topology:%'::text)
UNION ALL
 SELECT ((('core19-topology:'::text || t.row_no) || ':'::text) || t.entity_id) AS assertion_id,
    t.framework_id,
    t.entity_id,
    'core2019'::text AS source,
    t.topology,
    ('core2019:provider_topology:ring_cutoff='::text || t.ring_cutoff) AS method_key,
    'topologies_individual_with_domains.tsv:topology'::text AS source_field,
    'provider_unvalidated'::text AS status,
    t.assignment_scope,
    false AS method_complete,
    (lower(TRIM(BOTH FROM t.topology)) <> ALL (ARRAY[''::text, 'none'::text, 'null'::text, 'unknown'::text, 'error'::text, 'na'::text, 'n/a'::text, '*'::text])) AS is_answerable,
    jsonb_build_object('filename', t.filename, 'ring_cutoff', t.ring_cutoff, 'catenated_copies', t.catenated_copies, 'reported_refcode_unvalidated', t.reported_refcode, 'link_rule', t.link_rule, 'input_sha256', ( SELECT build_info.value
           FROM mofs_clean.build_info
          WHERE (build_info.key = 'core2019_topology_sha256'::text)), 'method_warning', 'older provider topology; not a fresh calculation on current coordinates') AS context
   FROM mofs_clean.core2019_topology_links t;


--
-- Name: topology_coverage; Type: VIEW; Schema: mofs_clean; Owner: -
--

CREATE VIEW mofs_clean.topology_coverage AS
 WITH t AS MATERIALIZED (
         SELECT DISTINCT topology_assertions.entity_id
           FROM mofs_clean.topology_assertions
          WHERE topology_assertions.is_answerable
        )
 SELECT e.source,
    count(DISTINCT a.framework_id) AS retained_materials,
    count(DISTINCT a.framework_id) FILTER (WHERE (t.entity_id IS NOT NULL)) AS with_topology
   FROM ((mofs.entries e
     JOIN mofs.accepted_entries a USING (entity_id))
     LEFT JOIN t USING (entity_id))
  GROUP BY e.source;


--
-- Name: arc_conditions; Type: TABLE; Schema: mofs_context; Owner: -
--

CREATE TABLE mofs_context.arc_conditions (
    source_file text NOT NULL,
    temperature_k double precision NOT NULL,
    component_pressure_bar double precision NOT NULL,
    p0_bar double precision,
    p1_bar double precision,
    fugacity_bar double precision,
    source_rows bigint,
    context jsonb
);


--
-- Name: adsorption; Type: VIEW; Schema: mofs_context; Owner: -
--

CREATE VIEW mofs_context.adsorption AS
 WITH a AS (
         SELECT o.observation_id,
            o.framework_id,
            o.entity_id,
            o.representation_id,
            o.record_id,
            o.property,
            o.value,
            o.unit,
            o.method,
            o.assignment_scope,
            o.origin,
            o.field,
            o.raw_json,
            o.raw_unit,
            o.status,
            o.context_json,
            o.rule_id,
            e.source,
            ((o.context_json)::jsonb || COALESCE(ac.context, '{}'::jsonb)) AS ctx
           FROM ((mofs_clean.observations o
             JOIN mofs.entries e USING (entity_id))
             LEFT JOIN mofs_context.arc_conditions ac ON (((e.source = 'arc'::text) AND (ac.source_file = ((o.context_json)::jsonb ->> 'gas_and_process_source'::text)) AND (ac.temperature_k = (((o.context_json)::jsonb ->> 'temperature_K'::text))::double precision) AND (ac.component_pressure_bar = (round(((((o.context_json)::jsonb ->> 'pressure_Pa'::text))::numeric / (100000)::numeric), 6))::double precision))))
          WHERE (o.property = 'adsorption_uptake'::text)
        )
 SELECT observation_id,
    framework_id,
    entity_id,
    representation_id,
    record_id,
    source,
    value,
    unit,
    method,
    assignment_scope,
    field,
    COALESCE((ctx ->> 'gas'::text),
        CASE
            WHEN ((source = 'arc'::text) AND ((ctx ->> 'gas_and_process_source'::text) = 'methane.csv'::text)) THEN 'CH4'::text
            ELSE NULL::text
        END, "substring"((ctx ->> 'gas_and_process_source'::text), '-([A-Za-z0-9]+)\.csv$'::text)) AS gas,
        CASE
            WHEN ((ctx ->> 'gas'::text) IS NOT NULL) THEN 'inherited_explicit_context'::text
            WHEN (source = 'arc'::text) THEN 'inferred_source_filename'::text
            ELSE 'unresolved'::text
        END AS gas_evidence,
        CASE
            WHEN ((ctx ->> 'mixture'::text) = ANY (ARRAY['true'::text, 'false'::text])) THEN ((ctx ->> 'mixture'::text))::boolean
            ELSE NULL::boolean
        END AS mixture,
    ((ctx ->> 'temperature_K'::text))::double precision AS temperature_k,
    ((ctx ->> 'pressure_Pa'::text))::double precision AS pressure_pa,
    COALESCE((ctx ->> 'pressure_role'::text), 'unspecified'::text) AS pressure_role,
        CASE
            WHEN ((source = 'boyd'::text) AND (field ~~ like_escape('excess\_%'::text, '\'::text))) THEN 'excess'::text
            WHEN ((source = 'boyd'::text) AND (field ~~ '%uptake%'::text)) THEN 'absolute'::text
            WHEN ((ctx ->> 'basis'::text) = ANY (ARRAY['absolute'::text, 'excess'::text])) THEN (ctx ->> 'basis'::text)
            ELSE 'unknown'::text
        END AS uptake_basis,
        CASE
            WHEN ((source = 'boyd'::text) AND (field !~~ like_escape('excess\_%'::text, '\'::text))) THEN 'inferred_provider_column_convention'::text
            WHEN (ctx ? 'basis_evidence'::text) THEN (ctx ->> 'basis_evidence'::text)
            WHEN ((ctx ->> 'basis'::text) = ANY (ARRAY['absolute'::text, 'excess'::text])) THEN 'inherited_explicit_context'::text
            ELSE 'unresolved'::text
        END AS basis_evidence,
        CASE
            WHEN ((source = 'boyd'::text) AND (field ~~ '%REPEAT_chg%'::text)) THEN 'REPEAT'::text
            WHEN (source = 'boyd'::text) THEN 'provider_default_unspecified'::text
            WHEN (ctx ? 'charge_model'::text) THEN (ctx ->> 'charge_model'::text)
            ELSE 'unspecified'::text
        END AS charge_model,
        CASE
            WHEN ((source = 'boyd'::text) AND (field ~~ '%REPEAT_chg%'::text)) THEN 'boyd:simulation:REPEAT'::text
            WHEN (source = 'boyd'::text) THEN 'boyd:simulation:provider_default_unspecified'::text
            ELSE ((((source || ':'::text) || COALESCE(method, 'unspecified'::text)) || ':'::text) || COALESCE((ctx ->> 'gas_and_process_source'::text), 'unspecified'::text))
        END AS calculation_key,
    ctx AS context
   FROM a;


--
-- Name: point_overrides; Type: TABLE; Schema: mofs_quality; Owner: -
--

CREATE TABLE mofs_quality.point_overrides (
    isotherm_id bigint NOT NULL,
    point_index bigint NOT NULL,
    component_index bigint NOT NULL,
    species_key text,
    pressure_raw double precision,
    pressure_pa double precision,
    uptake_raw double precision,
    uptake_mmol_g double precision,
    composition double precision,
    status text,
    raw_json text,
    original_uptake_unit text,
    conversion_factor double precision
);


--
-- Name: adsorption_points; Type: VIEW; Schema: mofs_context; Owner: -
--

CREATE VIEW mofs_context.adsorption_points AS
 SELECT p.isotherm_id,
    p.point_index,
    p.component_index,
    p.species_key,
    p.pressure_raw,
    p.pressure_pa,
    p.uptake_raw,
    COALESCE(f.uptake_mmol_g, p.uptake_mmol_g) AS uptake_mmol_g,
    p.composition,
    COALESCE(f.status, p.status) AS status,
    p.raw_json,
        CASE
            WHEN (f.isotherm_id IS NOT NULL) THEN 'mass_units_v1'::text
            WHEN (p.status = 'unit_normalized'::text) THEN 'original_normalization'::text
            ELSE 'unresolved_or_invalid'::text
        END AS normalization_rule
   FROM (mofs.adsorption_points p
     LEFT JOIN mofs_quality.point_overrides f USING (isotherm_id, point_index, component_index));


--
-- Name: pore_observations; Type: TABLE; Schema: mofs_recovered; Owner: -
--

CREATE TABLE mofs_recovered.pore_observations (
    assertion_id text NOT NULL,
    refcode text NOT NULL,
    framework_id bigint NOT NULL,
    property text NOT NULL,
    source_field text NOT NULL,
    value double precision NOT NULL,
    unit text NOT NULL,
    method text NOT NULL,
    context jsonb NOT NULL
);


--
-- Name: all_observations; Type: VIEW; Schema: mofs_context; Owner: -
--

CREATE VIEW mofs_context.all_observations AS
 SELECT ('base:'::text || o.observation_id) AS observation_key,
    o.framework_id,
    o.representation_id,
    o.entity_id,
    o.property,
    o.value,
    o.unit,
    o.method,
    o.assignment_scope,
    o.origin,
    o.status,
    (o.context_json)::jsonb AS context
   FROM mofs_context.observations o
UNION ALL
 SELECT ('recovered:'::text || p.assertion_id) AS observation_key,
    p.framework_id,
    NULL::text AS representation_id,
    NULL::text AS entity_id,
    p.property,
    p.value,
    p.unit,
    p.method,
    'material_reference'::text AS assignment_scope,
    'csd_stored_properties'::text AS origin,
    'provider_calculated'::text AS status,
    p.context
   FROM mofs_recovered.pore_observations p;


--
-- Name: build_info; Type: TABLE; Schema: mofs_context; Owner: -
--

CREATE TABLE mofs_context.build_info (
    key text NOT NULL,
    value text NOT NULL
);


--
-- Name: core_diameter_input; Type: TABLE; Schema: mofs_context; Owner: -
--

CREATE TABLE mofs_context.core_diameter_input (
    observation_id bigint,
    framework_id bigint,
    entity_id text,
    representation_id text,
    record_id bigint,
    property text,
    value double precision,
    unit text,
    method text,
    assignment_scope text,
    origin text,
    field text,
    raw_json text,
    raw_unit text,
    status text,
    context_json text,
    rule_id text,
    lcd double precision,
    pld double precision,
    lfpd double precision
);


--
-- Name: assertions; Type: TABLE; Schema: mofs_links; Owner: -
--

CREATE TABLE mofs_links.assertions (
    assertion_id text NOT NULL,
    campaign_id text NOT NULL,
    proposal_key text NOT NULL,
    left_representation text,
    right_representation text,
    relation text NOT NULL,
    status text NOT NULL,
    direction text NOT NULL,
    previously_related boolean NOT NULL,
    qualification text NOT NULL,
    evidence jsonb NOT NULL,
    CONSTRAINT assertions_check CHECK (((status <> 'supported'::text) OR ((left_representation IS NOT NULL) AND (right_representation IS NOT NULL)))),
    CONSTRAINT assertions_check1 CHECK (((relation <> 'provider_calculation_input_output'::text) OR (direction = 'left_to_right'::text))),
    CONSTRAINT assertions_check2 CHECK (((relation <> 'provider_refcode_chemical_conflict'::text) OR (status = 'conflict'::text))),
    CONSTRAINT assertions_check3 CHECK (((status <> 'supported'::text) OR (relation = ANY (ARRAY['same_observed_element_coordinates'::text, 'compatible_framework_and_geometry'::text, 'same_chemical_periodic_network'::text, 'coordinate_subset_preparation_relation'::text, 'provider_calculation_input_output'::text])))),
    CONSTRAINT assertions_direction_check CHECK ((direction = ANY (ARRAY['symmetric'::text, 'left_to_right'::text, 'unspecified'::text]))),
    CONSTRAINT assertions_status_check CHECK ((status = ANY (ARRAY['supported'::text, 'candidate'::text, 'conflict'::text, 'unresolved'::text])))
);


--
-- Name: build_info; Type: TABLE; Schema: mofs_links; Owner: -
--

CREATE TABLE mofs_links.build_info (
    key text NOT NULL,
    value text NOT NULL
);


--
-- Name: campaigns; Type: TABLE; Schema: mofs_links; Owner: -
--

CREATE TABLE mofs_links.campaigns (
    campaign_id text NOT NULL,
    metadata jsonb NOT NULL
);


--
-- Name: structure_bindings; Type: TABLE; Schema: mofs_links; Owner: -
--

CREATE TABLE mofs_links.structure_bindings (
    representation_id text NOT NULL,
    framework_id bigint NOT NULL,
    grouping_key text NOT NULL,
    coordinate_sha256 text NOT NULL,
    source_sha256 text,
    quality text NOT NULL,
    hydrogen_policy text NOT NULL,
    CONSTRAINT structure_bindings_coordinate_sha256_check CHECK ((coordinate_sha256 ~ '^[0-9a-f]{64}$'::text))
);


--
-- Name: supported_links; Type: VIEW; Schema: mofs_links; Owner: -
--

CREATE VIEW mofs_links.supported_links AS
 SELECT a.assertion_id,
    a.campaign_id,
    a.proposal_key,
    a.left_representation,
    a.right_representation,
    a.relation,
    a.status,
    a.direction,
    a.previously_related,
    a.qualification,
    a.evidence,
    l.framework_id AS left_framework_id,
    r.framework_id AS right_framework_id
   FROM ((mofs_links.assertions a
     JOIN mofs_links.structure_bindings l ON ((l.representation_id = a.left_representation)))
     JOIN mofs_links.structure_bindings r ON ((r.representation_id = a.right_representation)))
  WHERE (a.status = 'supported'::text);


--
-- Name: material_relationships; Type: VIEW; Schema: mofs_links; Owner: -
--

CREATE VIEW mofs_links.material_relationships AS
 SELECT left_framework_id,
    right_framework_id,
    relation,
    direction,
    count(*) AS evidence_count
   FROM mofs_links.supported_links
  GROUP BY left_framework_id, right_framework_id, relation, direction;


--
-- Name: new_material_pairs; Type: VIEW; Schema: mofs_links; Owner: -
--

CREATE VIEW mofs_links.new_material_pairs AS
 SELECT LEAST(left_framework_id, right_framework_id) AS left_framework_id,
    GREATEST(left_framework_id, right_framework_id) AS right_framework_id,
    array_agg(DISTINCT relation ORDER BY relation) AS relations
   FROM mofs_links.supported_links
  WHERE ((left_framework_id <> right_framework_id) AND (NOT previously_related))
  GROUP BY LEAST(left_framework_id, right_framework_id), GREATEST(left_framework_id, right_framework_id);


--
-- Name: reviewed_framework_assignments; Type: TABLE; Schema: mofs_links; Owner: -
--

CREATE TABLE mofs_links.reviewed_framework_assignments (
    entity_id text NOT NULL,
    framework_id bigint NOT NULL,
    relation text NOT NULL,
    evidence jsonb NOT NULL
);


--
-- Name: synmof; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.synmof (
    row_id text NOT NULL,
    filename text NOT NULL,
    variant text NOT NULL,
    refcode text,
    temperature_c double precision,
    time_h double precision,
    yield_percent double precision,
    assessment text NOT NULL
);


--
-- Name: links; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.links (
    source text NOT NULL,
    subject_id text NOT NULL,
    target_refcode text NOT NULL,
    target_scope text NOT NULL,
    relation text NOT NULL,
    confidence text NOT NULL,
    method text NOT NULL,
    evidence jsonb NOT NULL,
    CONSTRAINT links_confidence_check CHECK ((confidence = ANY (ARRAY['high'::text, 'medium'::text, 'low'::text]))),
    CONSTRAINT links_target_scope_check CHECK ((target_scope = ANY (ARRAY['full_refcode'::text, 'refcode_family'::text])))
);


--
-- Name: coordinate_equivalences; Type: TABLE; Schema: mofs_quality; Owner: -
--

CREATE TABLE mofs_quality.coordinate_equivalences (
    left_representation text NOT NULL,
    right_representation text NOT NULL,
    left_framework_id bigint,
    right_framework_id bigint,
    payload_sha256 text,
    relation text,
    hydrogen_incomplete boolean,
    automatic_material_merge boolean
);


--
-- Name: imports; Type: TABLE; Schema: mofs_recovered; Owner: -
--

CREATE TABLE mofs_recovered.imports (
    run_id text NOT NULL,
    manifest_sha256 text NOT NULL,
    manifest jsonb NOT NULL,
    installed_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: spacegroup_numbers; Type: TABLE; Schema: mofs_source_data; Owner: -
--

CREATE TABLE mofs_source_data.spacegroup_numbers (
    entity_id text NOT NULL,
    value text NOT NULL,
    provenance text
);


--
-- Name: area_decisions; Type: TABLE; Schema: mofs_quality; Owner: -
--

CREATE TABLE mofs_quality.area_decisions (
    entity_id text NOT NULL,
    framework_id bigint,
    representation_id text,
    record_id bigint,
    volume_a3 double precision,
    density_g_cm3 double precision,
    rho double precision,
    kind text NOT NULL,
    area_field text,
    g_field text,
    v_field text,
    area double precision,
    g double precision,
    v double precision,
    decision text
);


--
-- Name: build_info; Type: TABLE; Schema: mofs_quality; Owner: -
--

CREATE TABLE mofs_quality.build_info (
    key text NOT NULL,
    value text NOT NULL
);


--
-- Name: entry_representation_candidates; Type: TABLE; Schema: mofs_quality; Owner: -
--

CREATE TABLE mofs_quality.entry_representation_candidates (
    entity_id text NOT NULL,
    candidates bigint,
    single_candidate text
);


--
-- Name: observation_context; Type: VIEW; Schema: mofs_quality; Owner: -
--

CREATE VIEW mofs_quality.observation_context AS
 SELECT o.observation_key,
        CASE
            WHEN (a.observation_id IS NOT NULL) THEN a.context
            ELSE o.context
        END AS context,
        CASE
            WHEN (a.observation_id IS NOT NULL) THEN 'typed_adsorption_context'::text
            ELSE 'observation_context'::text
        END AS context_route
   FROM (mofs_context.all_observations o
     LEFT JOIN mofs_context.adsorption a ON ((o.observation_key = ('base:'::text || a.observation_id))));


--
-- Name: observation_representation_links; Type: VIEW; Schema: mofs_quality; Owner: -
--

CREATE VIEW mofs_quality.observation_representation_links AS
 SELECT o.observation_key,
    o.framework_id,
    o.entity_id,
    o.representation_id AS explicit_representation,
        CASE
            WHEN (o.representation_id IS NOT NULL) THEN o.representation_id
            WHEN ((o.assignment_scope = 'source_structure'::text) AND (c.candidates = 1)) THEN c.single_candidate
            ELSE NULL::text
        END AS resolved_representation,
        CASE
            WHEN (o.representation_id IS NOT NULL) THEN 'direct'::text
            WHEN ((o.assignment_scope = 'source_structure'::text) AND (c.candidates = 1)) THEN 'unique_source_structure_key'::text
            WHEN ((o.assignment_scope = 'source_structure'::text) AND (c.candidates > 1)) THEN 'ambiguous_source_provenance'::text
            ELSE 'reference_only'::text
        END AS link_status
   FROM (mofs_context.all_observations o
     LEFT JOIN mofs_quality.entry_representation_candidates c USING (entity_id));


--
-- Name: all_observations; Type: VIEW; Schema: mofs_recovered; Owner: -
--

CREATE VIEW mofs_recovered.all_observations AS
 SELECT ('base:'::text || (o.observation_id)::text) AS observation_key,
    o.framework_id,
    o.representation_id,
    o.entity_id,
    o.property,
    o.value,
    o.unit,
    o.method,
    o.assignment_scope,
    o.origin,
    o.status,
    (o.context_json)::jsonb AS context
   FROM mofs_clean.observations o
UNION ALL
 SELECT ('recovered:'::text || p.assertion_id) AS observation_key,
    p.framework_id,
    NULL::text AS representation_id,
    NULL::text AS entity_id,
    p.property,
    p.value,
    p.unit,
    p.method,
    'material_reference'::text AS assignment_scope,
    'csd_stored_properties'::text AS origin,
    'provider_calculated'::text AS status,
    p.context
   FROM mofs_recovered.pore_observations p;


--
-- Name: csd_entries; Type: TABLE; Schema: mofs_recovered; Owner: -
--

CREATE TABLE mofs_recovered.csd_entries (
    refcode text NOT NULL,
    framework_id bigint,
    status text NOT NULL,
    attachment_ready boolean NOT NULL,
    payload jsonb NOT NULL
);


--
-- Name: fragment_outputs; Type: TABLE; Schema: mofs_recovered; Owner: -
--

CREATE TABLE mofs_recovered.fragment_outputs (
    group_id text NOT NULL,
    role text NOT NULL,
    ordinal integer NOT NULL,
    raw_smiles text NOT NULL,
    parses boolean NOT NULL,
    sanitizes boolean NOT NULL,
    placeholder boolean NOT NULL,
    contains_carbon boolean,
    canonical_smiles text,
    sanitization_error text,
    accepted boolean NOT NULL,
    CONSTRAINT fragment_outputs_check CHECK (((NOT accepted) OR (parses AND (NOT placeholder)))),
    CONSTRAINT fragment_outputs_role_check CHECK ((role = ANY (ARRAY['node'::text, 'linker'::text])))
);


--
-- Name: fragment_runs; Type: TABLE; Schema: mofs_recovered; Owner: -
--

CREATE TABLE mofs_recovered.fragment_runs (
    group_id text NOT NULL,
    framework_id bigint,
    source text NOT NULL,
    source_sha256 text NOT NULL,
    mofid_status text NOT NULL,
    attachment text NOT NULL,
    evidence_sha256 text NOT NULL,
    derived_cif_sha256 text,
    method_commit text,
    input_recipe text,
    identifiers_json jsonb NOT NULL,
    error text
);


--
-- Name: node_linker_assertions; Type: VIEW; Schema: mofs_recovered; Owner: -
--

CREATE VIEW mofs_recovered.node_linker_assertions AS
 SELECT ((('provider:'::text || c.assertion_id) || ':'::text) || (a.framework_id)::text) AS assertion_key,
    a.framework_id,
    NULL::text AS representation_id,
        CASE c.namespace
            WHEN 'smiles:nodes'::text THEN 'node'::text
            ELSE 'linker'::text
        END AS role,
    c.value AS raw_smiles,
    NULL::text AS canonical_smiles,
    ((('provider:'::text || c.release_id) || ':'::text) || c.source_field) AS method,
    'provider_reported'::text AS origin,
    NULL::boolean AS parses,
    NULL::boolean AS sanitizes,
    (c.evidence_json)::jsonb AS context
   FROM (mofs.chemistry_assertions c
     JOIN mofs.accepted_entries a USING (entity_id))
  WHERE (c.namespace = ANY (ARRAY['smiles:nodes'::text, 'smiles:linkers'::text]))
UNION ALL
 SELECT ((((('computed:'::text || f.group_id) || ':'::text) || f.role) || ':'::text) || (f.ordinal)::text) AS assertion_key,
    r.framework_id,
    r.group_id AS representation_id,
    f.role,
    f.raw_smiles,
    f.canonical_smiles,
    ('MOFid:'::text || r.method_commit) AS method,
    'computed'::text AS origin,
    f.parses,
    f.sanitizes,
    jsonb_build_object('input_sha256', r.source_sha256, 'derived_cif_sha256', r.derived_cif_sha256, 'input_recipe', r.input_recipe, 'mofid_status', r.mofid_status, 'decomposition_independently_validated', false, 'sanitization_is_admission_gate', false) AS context
   FROM (mofs_recovered.fragment_outputs f
     JOIN mofs_recovered.fragment_runs r USING (group_id))
  WHERE f.accepted;


--
-- Name: accepted_reference_links; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.accepted_reference_links AS
 SELECT source,
    subject_id,
    target_refcode,
    target_scope,
    relation,
    confidence,
    method,
    evidence
   FROM mofs_reported.links l
  WHERE ((confidence = ANY (ARRAY['high'::text, 'medium'::text])) AND (relation = ANY (ARRAY['material_reference'::text, 'source_reported_reference'::text])) AND (NOT (EXISTS ( SELECT 1
           FROM mofs_reported.synmof s
          WHERE ((l.source = 'synmof'::text) AND (s.row_id = l.subject_id) AND (s.assessment <> 'source_reported'::text))))));


--
-- Name: arc_membership; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.arc_membership (
    row_id text NOT NULL,
    structure_key text NOT NULL,
    provider_selected boolean,
    provider_subdatabase text
);


--
-- Name: arc_entries; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.arc_entries AS
 SELECT e.entity_id,
    e.native_key,
    regexp_replace(e.native_key, '_repeat$'::text, ''::text) AS structure_key,
    (e.native_key ~~ '%\_repeat'::text) AS repeat_calculation,
        CASE
            WHEN (e.native_key ~~ '%\_repeat'::text) THEN 'REPEAT'::text
            ELSE NULL::text
        END AS charge_method,
    a.framework_id,
    b.provider_selected,
    b.provider_subdatabase,
    (e.native_key ~~ 'DB0-m29\_%'::text) AS withdrawn_m29
   FROM ((mofs.entries e
     JOIN mofs.accepted_entries a USING (entity_id))
     LEFT JOIN mofs_reported.arc_membership b ON ((regexp_replace(b.structure_key, '\.cif$'::text, ''::text) = regexp_replace(e.native_key, '_repeat$'::text, ''::text))))
  WHERE (e.source = 'arc'::text);


--
-- Name: arc_structures; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.arc_structures AS
 SELECT structure_key,
    framework_id,
    bool_or(repeat_calculation) AS has_repeat_calculation,
    bool_or(provider_selected) AS provider_selected,
    bool_or(withdrawn_m29) AS withdrawn_m29
   FROM mofs_release.arc_entries
  GROUP BY structure_key, framework_id;


--
-- Name: bio_labels; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.bio_labels (
    row_id text NOT NULL,
    refcode text,
    label text NOT NULL,
    interpretation text DEFAULT 'provider_screening_category'::text NOT NULL
);


--
-- Name: bio_classification; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.bio_classification AS
 SELECT b.row_id,
    b.refcode,
    b.label,
    b.interpretation,
    a.framework_id
   FROM ((mofs_reported.bio_labels b
     LEFT JOIN mofs.entries e ON (((e.source = 'bio'::text) AND (e.native_key = b.refcode))))
     LEFT JOIN mofs.accepted_entries a USING (entity_id));


--
-- Name: rows; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
)
PARTITION BY LIST (dataset);


--
-- Name: record_values; Type: VIEW; Schema: mofs_reported; Owner: -
--

CREATE VIEW mofs_reported.record_values AS
 SELECT r.dataset,
    r.row_id,
    r.table_id,
    r.ordinal,
    r.locator,
    COALESCE(r.payload, (b.payload_json)::jsonb) AS payload,
    r.content_sha256,
    r.blank,
    r.base_record_id
   FROM (mofs_reported.rows r
     LEFT JOIN mofs.records b ON ((b.id = r.base_record_id)));


--
-- Name: tables; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.tables (
    table_id text NOT NULL,
    dataset text NOT NULL,
    artifact text NOT NULL,
    locator text NOT NULL,
    headers jsonb,
    role text
);


--
-- Name: boyd_pore_properties; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.boyd_pore_properties AS
 SELECT r.row_id,
    (r.payload ->> 0) AS structure_key,
    mofs_reported.finite_number((r.payload ->> 34)) AS largest_cavity_diameter,
    mofs_reported.finite_number((r.payload ->> 35)) AS pore_limiting_diameter,
    mofs_reported.finite_number((r.payload ->> 36)) AS free_path_cavity_diameter,
    'angstrom'::text AS unit,
    'provider_header_rotation_v1'::text AS method,
    'inferred_mapping_from_order_and_independent_geometry'::text AS status
   FROM (mofs_reported.record_values r
     JOIN mofs_reported.tables t USING (table_id))
  WHERE ((r.dataset = 'boyd'::text) AND (t.locator ~~ '%!all_MOFs_screening_data.csv'::text) AND ((t.headers ->> 34) = 'largest_free_sphere_diameter [A]'::text) AND ((t.headers ->> 35) = 'largest_included_sphere_along_free_sphere_path_diameter [A]'::text) AND ((t.headers ->> 36) = 'largest_included_sphere_diameter [A]'::text) AND (mofs_reported.finite_number((r.payload ->> 35)) >= (0)::double precision) AND (mofs_reported.finite_number((r.payload ->> 34)) >= mofs_reported.finite_number((r.payload ->> 36))) AND (mofs_reported.finite_number((r.payload ->> 36)) >= mofs_reported.finite_number((r.payload ->> 35))));


--
-- Name: boyd_observations; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.boyd_observations AS
 SELECT ((('boyd-pore:'::text || p.row_id) || ':'::text) || v.property) AS observation_key,
    NULL::text AS representation_id,
    e.entity_id,
    v.property,
    v.value,
    p.unit,
    p.method,
        CASE
            WHEN (a.framework_id IS NULL) THEN 'unlinked_source_record'::text
            ELSE 'source_structure'::text
        END AS assignment_scope,
    'boyd_provider'::text AS origin,
    p.status,
    jsonb_build_object('source_row_id', p.row_id, 'source_key', p.structure_key, 'interpretation', 'explicit_header_rotation') AS context,
    a.framework_id
   FROM (((mofs_release.boyd_pore_properties p
     CROSS JOIN LATERAL ( VALUES ('largest_cavity_diameter'::text,p.largest_cavity_diameter), ('pore_limiting_diameter'::text,p.pore_limiting_diameter), ('free_path_cavity_diameter'::text,p.free_path_cavity_diameter)) v(property, value))
     LEFT JOIN mofs.entries e ON (((e.source = 'boyd'::text) AND (e.native_key = p.structure_key))))
     LEFT JOIN mofs.accepted_entries a USING (entity_id));


--
-- Name: build_info; Type: TABLE; Schema: mofs_release; Owner: -
--

CREATE TABLE mofs_release.build_info (
    key text NOT NULL,
    value jsonb NOT NULL
);


--
-- Name: core2025_associated_refcodes; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.core2025_associated_refcodes AS
 SELECT e.entity_id,
    e.native_key,
    a.framework_id,
    i.key AS identifier,
    'associated_through_legacy_group'::text AS evidence
   FROM ((mofs.entries e
     JOIN mofs.accepted_entries a USING (entity_id))
     JOIN mofs.identifiers i USING (framework_id))
  WHERE ((e.source = 'core2025'::text) AND (i.key ~~ 'CSD:%'::text));


--
-- Name: core2025_refcodes; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.core2025_refcodes AS
 SELECT source_key,
    origin,
    subset,
    refcode,
    'provider_direct'::text AS evidence,
    framework_id,
    representation_id,
    decision
   FROM mofs.core2025_import_audit
  WHERE ((refcode IS NOT NULL) AND (refcode <> ''::text));


--
-- Name: decision_history; Type: TABLE; Schema: mofs_release; Owner: -
--

CREATE TABLE mofs_release.decision_history (
    decision_key text NOT NULL,
    decision jsonb NOT NULL,
    historical_only boolean DEFAULT true NOT NULL,
    CONSTRAINT decision_history_historical_only_check CHECK (historical_only)
);


--
-- Name: fragments; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.fragments AS
 SELECT r.framework_id,
    r.source,
    r.group_id,
    r.mofid_status,
    r.attachment,
    r.method_commit,
    f.role,
    f.ordinal,
    f.raw_smiles,
    f.canonical_smiles,
    f.parses,
    f.sanitizes,
    f.placeholder,
    f.contains_carbon,
    f.accepted
   FROM (mofs_recovered.fragment_runs r
     JOIN mofs_recovered.fragment_outputs f USING (group_id));


--
-- Name: frameworks; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.frameworks AS
 SELECT framework_id
   FROM mofs.frameworks;


--
-- Name: historical_properties; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.historical_properties AS
 SELECT observation_key,
    representation_id,
    entity_id,
    property,
    value,
    unit,
    method,
    assignment_scope,
    origin,
    status,
    context,
    framework_id
   FROM mofs_context.all_observations o;


--
-- Name: nist_curves; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.nist_curves (
    row_id text NOT NULL,
    isotherm_id text NOT NULL,
    adsorbent_key text NOT NULL,
    adsorbent_name text,
    paper_doi text,
    category text,
    temperature_k double precision,
    pressure_unit text,
    adsorption_unit text,
    gases jsonb NOT NULL,
    point_count integer NOT NULL
);


--
-- Name: nist_adsorbents; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.nist_adsorbents AS
 SELECT DISTINCT nist_curves.adsorbent_key,
    nist_curves.adsorbent_name
   FROM mofs_reported.nist_curves
UNION
 SELECT (r.payload ->> 'hashkey'::text) AS adsorbent_key,
    (r.payload ->> 'name'::text) AS adsorbent_name
   FROM (mofs_reported.record_values r
     JOIN mofs_reported.tables t USING (table_id))
  WHERE ((r.dataset = 'nist'::text) AND (t.locator ~~ '%::Adsorbents'::text));


--
-- Name: nist_co2_curves; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.nist_co2_curves AS
 SELECT row_id,
    isotherm_id,
    adsorbent_key,
    adsorbent_name,
    paper_doi,
    category,
    temperature_k,
    pressure_unit,
    adsorption_unit,
    gases,
    point_count,
    (jsonb_array_length(gases) > 1) AS mixture
   FROM mofs_reported.nist_curves c
  WHERE (EXISTS ( SELECT 1
           FROM jsonb_array_elements(c.gases) gas(value)
          WHERE (((gas.value ->> 'InChIKey'::text) = 'CURLTUGMZLYLDI-UHFFFAOYSA-N'::text) OR (lower((gas.value ->> 'name'::text)) = ANY (ARRAY['carbon dioxide'::text, 'co2'::text])))));


--
-- Name: nist_curves; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.nist_curves AS
 SELECT row_id,
    isotherm_id,
    adsorbent_key,
    adsorbent_name,
    paper_doi,
    category,
    temperature_k,
    pressure_unit,
    adsorption_unit,
    gases,
    point_count
   FROM mofs_reported.nist_curves;


--
-- Name: nist_points; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.nist_points AS
 SELECT c.row_id AS curve_row_id,
    c.isotherm_id,
    c.adsorbent_key,
    point.ordinality AS point_number,
    point.value AS reported_point,
    c.pressure_unit,
    c.adsorption_unit
   FROM ((mofs_reported.nist_curves c
     JOIN mofs_reported.record_values r ON (((r.dataset = 'nist'::text) AND (r.row_id = c.row_id))))
     CROSS JOIN LATERAL jsonb_array_elements((r.payload -> 'isotherm_data'::text)) WITH ORDINALITY point(value, ordinality));


--
-- Name: park; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.park (
    row_id text NOT NULL,
    product_id text NOT NULL,
    paper_doi text,
    product_label text,
    temperature_k double precision,
    metals jsonb NOT NULL,
    flags jsonb NOT NULL,
    duplicate_of text
);


--
-- Name: park_all_rows; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.park_all_rows AS
 SELECT p.row_id,
    p.product_id,
    p.paper_doi,
    p.product_label,
    p.temperature_k,
    p.metals,
    p.flags,
    p.duplicate_of,
    r.payload AS reported_data
   FROM (mofs_reported.park p
     JOIN mofs_reported.record_values r ON (((r.dataset = 'park'::text) AND (r.row_id = p.row_id))));


--
-- Name: park_procedures; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.park_procedures AS
 SELECT p.row_id,
    p.product_id,
    p.paper_doi,
    p.product_label,
    p.temperature_k,
    p.metals,
    p.flags,
    p.duplicate_of,
    r.payload AS reported_data
   FROM (mofs_reported.park p
     JOIN mofs_reported.record_values r ON (((r.dataset = 'park'::text) AND (r.row_id = p.row_id))))
  WHERE (p.duplicate_of IS NULL);


--
-- Name: properties; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.properties AS
 SELECT o.observation_key,
    o.representation_id,
    o.entity_id,
    o.property,
    o.value,
    o.unit,
    o.method,
    o.assignment_scope,
    o.origin,
    o.status,
    o.context,
    o.framework_id
   FROM mofs_release.historical_properties o
  WHERE (NOT (EXISTS ( SELECT 1
           FROM mofs.entries e
          WHERE ((e.entity_id = o.entity_id) AND (e.source = 'arc'::text) AND (e.native_key ~~ 'DB0-m29\_%'::text)))))
UNION ALL
 SELECT boyd_observations.observation_key,
    boyd_observations.representation_id,
    boyd_observations.entity_id,
    boyd_observations.property,
    boyd_observations.value,
    boyd_observations.unit,
    boyd_observations.method,
    boyd_observations.assignment_scope,
    boyd_observations.origin,
    boyd_observations.status,
    boyd_observations.context,
    boyd_observations.framework_id
   FROM mofs_release.boyd_observations;


--
-- Name: reconstruction_info; Type: TABLE; Schema: mofs_release; Owner: -
--

CREATE TABLE mofs_release.reconstruction_info (
    key text NOT NULL,
    value jsonb NOT NULL
);


--
-- Name: reference_index; Type: MATERIALIZED VIEW; Schema: mofs_release; Owner: -
--

CREATE MATERIALIZED VIEW mofs_release.reference_index AS
 SELECT DISTINCT SUBSTRING(key FROM 5) AS refcode,
    SUBSTRING(key FROM 5 FOR 6) AS family,
    key,
    framework_id
   FROM mofs.identifiers i
  WHERE (key ~ '^CSD:[A-Z]{6}([0-9]{2})?$'::text)
  WITH NO DATA;


--
-- Name: reference_frameworks; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.reference_frameworks AS
 SELECT DISTINCT l.source,
    l.subject_id,
    l.target_refcode,
    l.target_scope,
    l.relation,
    l.confidence,
    l.method,
    i.framework_id,
    i.key AS matched_identifier
   FROM (mofs_release.accepted_reference_links l
     JOIN mofs_release.reference_index i ON ((((l.target_scope = 'full_refcode'::text) AND (i.refcode = l.target_refcode)) OR ((l.target_scope = 'refcode_family'::text) AND (i.family = l.target_refcode)))));


--
-- Name: csd; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.csd (
    refcode text NOT NULL,
    row_id text NOT NULL,
    formula text,
    has_disorder boolean,
    has_3d_structure boolean,
    paper_doi text,
    synonyms jsonb NOT NULL,
    metals jsonb NOT NULL
);


--
-- Name: csd_models; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.csd_models (
    refcode text NOT NULL,
    artifact text NOT NULL,
    member text NOT NULL,
    sha256 text NOT NULL,
    cif text NOT NULL
);


--
-- Name: reference_structures; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.reference_structures AS
 SELECT c.refcode,
    c.row_id,
    c.formula,
    c.has_disorder,
    c.has_3d_structure,
    c.paper_doi,
    c.synonyms,
    c.metals,
    m.artifact,
    m.member,
    m.sha256,
    m.cif,
    e.entity_id,
    a.framework_id,
        CASE
            WHEN (a.framework_id IS NOT NULL) THEN 'accepted_structural_group'::text
            ELSE 'deposited_reference_only'::text
        END AS assignment_status
   FROM (((mofs_reported.csd c
     JOIN mofs_reported.csd_models m USING (refcode))
     LEFT JOIN mofs.entries e ON (((e.source = 'csd'::text) AND (e.native_key = c.refcode))))
     LEFT JOIN mofs.accepted_entries a USING (entity_id));


--
-- Name: reported_records; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.reported_records AS
 SELECT r.dataset,
    r.row_id,
    r.table_id,
    r.ordinal,
    r.locator,
    r.payload,
    r.content_sha256,
    r.blank,
    r.base_record_id,
    t.artifact,
    t.locator AS table_locator,
    t.headers,
    t.role
   FROM (mofs_reported.record_values r
     JOIN mofs_reported.tables t USING (table_id, dataset));


--
-- Name: reported_fields; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.reported_fields AS
 SELECT r.dataset,
    r.row_id,
    f.field,
    f.value,
    'source_reported'::text AS status
   FROM (mofs_release.reported_records r
     CROSS JOIN LATERAL ( SELECT jsonb_each.key AS field,
            jsonb_each.value
           FROM jsonb_each(
                CASE
                    WHEN (jsonb_typeof(r.payload) = 'object'::text) THEN r.payload
                    ELSE '{}'::jsonb
                END) jsonb_each(key, value)
        UNION ALL
         SELECT COALESCE((r.headers ->> ((v.ordinality)::integer - 1)), ('column_'::text || v.ordinality)) AS "coalesce",
            v.value
           FROM jsonb_array_elements(
                CASE
                    WHEN (jsonb_typeof(r.payload) = 'array'::text) THEN r.payload
                    ELSE '[]'::jsonb
                END) WITH ORDINALITY v(value, ordinality)) f);


--
-- Name: saved_record_links; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.saved_record_links AS
 SELECT DISTINCT r.dataset,
    r.row_id,
    rl.entity_id,
    a.framework_id,
    a.assignment_scope
   FROM ((mofs_reported.rows r
     JOIN mofs.record_links rl ON ((rl.record_id = r.base_record_id)))
     JOIN mofs.accepted_entries a USING (entity_id));


--
-- Name: structure_provenance; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.structure_provenance AS
 SELECT representation_id,
    source,
    source_key,
    material_origin,
    representation_origin,
    evidence
   FROM mofs.representation_provenance;


--
-- Name: structures; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.structures AS
 SELECT representation_id,
    grouping_key,
    chemical_group,
    quality,
    hydrogen_policy,
    dimension_status,
    source_sha256,
    sites,
    composition_json,
    volume_a3,
    density_g_cm3,
    coordinate_payload,
    raw_locator,
    framework_id
   FROM mofs.representations r;


--
-- Name: synmof_conditions; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.synmof_conditions AS
 SELECT s.row_id,
    s.filename,
    s.variant,
    s.refcode,
    s.temperature_c,
    s.time_h,
    s.yield_percent,
    s.assessment,
    r.payload AS reported_data
   FROM (mofs_reported.synmof s
     JOIN mofs_reported.record_values r ON (((r.dataset = 'synmof'::text) AND (r.row_id = s.row_id))));


--
-- Name: synmof_structures; Type: VIEW; Schema: mofs_release; Owner: -
--

CREATE VIEW mofs_release.synmof_structures AS
 SELECT s.row_id,
    s.filename,
    s.variant,
    s.refcode,
    s.temperature_c,
    s.time_h,
    s.yield_percent,
    s.assessment,
    r.payload AS reported_data
   FROM (mofs_reported.synmof s
     JOIN mofs_reported.record_values r ON (((r.dataset = 'synmof'::text) AND (r.row_id = s.row_id))))
  WHERE (s.variant = 'A'::text);


--
-- Name: rows_arc; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows_arc (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
);


--
-- Name: rows_bio; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows_bio (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
);


--
-- Name: rows_boyd; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows_boyd (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
);


--
-- Name: rows_core2019; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows_core2019 (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
);


--
-- Name: rows_core2025; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows_core2025 (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
);


--
-- Name: rows_csd; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows_csd (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
);


--
-- Name: rows_mofsimplify; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows_mofsimplify (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
);


--
-- Name: rows_mofxdb; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows_mofxdb (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
);


--
-- Name: rows_nist; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows_nist (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
);


--
-- Name: rows_park; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows_park (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
);


--
-- Name: rows_qmof; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows_qmof (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
);


--
-- Name: rows_synmof; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows_synmof (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
);


--
-- Name: rows_ws24; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.rows_ws24 (
    dataset text NOT NULL,
    row_id text NOT NULL,
    table_id text NOT NULL,
    ordinal bigint NOT NULL,
    locator text NOT NULL,
    payload jsonb,
    content_sha256 text NOT NULL,
    blank boolean NOT NULL,
    base_record_id bigint,
    CONSTRAINT rows_check CHECK (((payload IS NOT NULL) OR (base_record_id IS NOT NULL)))
);


--
-- Name: sources; Type: TABLE; Schema: mofs_reported; Owner: -
--

CREATE TABLE mofs_reported.sources (
    dataset text NOT NULL,
    manifest jsonb NOT NULL
);


--
-- Name: imports; Type: TABLE; Schema: mofs_source_data; Owner: -
--

CREATE TABLE mofs_source_data.imports (
    source text NOT NULL,
    sha256 text NOT NULL,
    source_rows integer NOT NULL,
    imported_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: rows_arc; Type: TABLE ATTACH; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows ATTACH PARTITION mofs_reported.rows_arc FOR VALUES IN ('arc');


--
-- Name: rows_bio; Type: TABLE ATTACH; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows ATTACH PARTITION mofs_reported.rows_bio FOR VALUES IN ('bio');


--
-- Name: rows_boyd; Type: TABLE ATTACH; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows ATTACH PARTITION mofs_reported.rows_boyd FOR VALUES IN ('boyd');


--
-- Name: rows_core2019; Type: TABLE ATTACH; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows ATTACH PARTITION mofs_reported.rows_core2019 FOR VALUES IN ('core2019');


--
-- Name: rows_core2025; Type: TABLE ATTACH; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows ATTACH PARTITION mofs_reported.rows_core2025 FOR VALUES IN ('core2025');


--
-- Name: rows_csd; Type: TABLE ATTACH; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows ATTACH PARTITION mofs_reported.rows_csd FOR VALUES IN ('csd');


--
-- Name: rows_mofsimplify; Type: TABLE ATTACH; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows ATTACH PARTITION mofs_reported.rows_mofsimplify FOR VALUES IN ('mofsimplify');


--
-- Name: rows_mofxdb; Type: TABLE ATTACH; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows ATTACH PARTITION mofs_reported.rows_mofxdb FOR VALUES IN ('mofxdb');


--
-- Name: rows_nist; Type: TABLE ATTACH; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows ATTACH PARTITION mofs_reported.rows_nist FOR VALUES IN ('nist');


--
-- Name: rows_park; Type: TABLE ATTACH; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows ATTACH PARTITION mofs_reported.rows_park FOR VALUES IN ('park');


--
-- Name: rows_qmof; Type: TABLE ATTACH; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows ATTACH PARTITION mofs_reported.rows_qmof FOR VALUES IN ('qmof');


--
-- Name: rows_synmof; Type: TABLE ATTACH; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows ATTACH PARTITION mofs_reported.rows_synmof FOR VALUES IN ('synmof');


--
-- Name: rows_ws24; Type: TABLE ATTACH; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows ATTACH PARTITION mofs_reported.rows_ws24 FOR VALUES IN ('ws24');


--
-- Name: accepted_entries accepted_entries_pkey; Type: CONSTRAINT; Schema: mofs; Owner: -
--

ALTER TABLE ONLY mofs.accepted_entries
    ADD CONSTRAINT accepted_entries_pkey PRIMARY KEY (entity_id);


--
-- Name: core2025_import_audit core2025_import_audit_pkey; Type: CONSTRAINT; Schema: mofs; Owner: -
--

ALTER TABLE ONLY mofs.core2025_import_audit
    ADD CONSTRAINT core2025_import_audit_pkey PRIMARY KEY (source_key);


--
-- Name: curve_links curve_links_pkey; Type: CONSTRAINT; Schema: mofs; Owner: -
--

ALTER TABLE ONLY mofs.curve_links
    ADD CONSTRAINT curve_links_pkey PRIMARY KEY (isotherm_id, framework_id, route);


--
-- Name: element_presence element_presence_pkey; Type: CONSTRAINT; Schema: mofs; Owner: -
--

ALTER TABLE ONLY mofs.element_presence
    ADD CONSTRAINT element_presence_pkey PRIMARY KEY (representation_id, element);


--
-- Name: entry_links entry_links_pkey; Type: CONSTRAINT; Schema: mofs; Owner: -
--

ALTER TABLE ONLY mofs.entry_links
    ADD CONSTRAINT entry_links_pkey PRIMARY KEY (entity_id, framework_id, route, scope);


--
-- Name: excluded_frameworks excluded_materials_pkey; Type: CONSTRAINT; Schema: mofs; Owner: -
--

ALTER TABLE ONLY mofs.excluded_frameworks
    ADD CONSTRAINT excluded_materials_pkey PRIMARY KEY (grouping_key);


--
-- Name: excluded_representations excluded_representations_pkey; Type: CONSTRAINT; Schema: mofs; Owner: -
--

ALTER TABLE ONLY mofs.excluded_representations
    ADD CONSTRAINT excluded_representations_pkey PRIMARY KEY (representation_id);


--
-- Name: identifiers identifiers_pkey; Type: CONSTRAINT; Schema: mofs; Owner: -
--

ALTER TABLE ONLY mofs.identifiers
    ADD CONSTRAINT identifiers_pkey PRIMARY KEY (framework_id, key);


--
-- Name: frameworks mofs_pkey; Type: CONSTRAINT; Schema: mofs; Owner: -
--

ALTER TABLE ONLY mofs.frameworks
    ADD CONSTRAINT mofs_pkey PRIMARY KEY (framework_id);


--
-- Name: names names_pkey; Type: CONSTRAINT; Schema: mofs; Owner: -
--

ALTER TABLE ONLY mofs.names
    ADD CONSTRAINT names_pkey PRIMARY KEY (framework_id, name_id);


--
-- Name: observations observations_pkey; Type: CONSTRAINT; Schema: mofs; Owner: -
--

ALTER TABLE ONLY mofs.observations
    ADD CONSTRAINT observations_pkey PRIMARY KEY (observation_id);


--
-- Name: procedure_links procedure_links_pkey; Type: CONSTRAINT; Schema: mofs; Owner: -
--

ALTER TABLE ONLY mofs.procedure_links
    ADD CONSTRAINT procedure_links_pkey PRIMARY KEY (procedure_id, framework_id, scope);


--
-- Name: representations representations_pkey; Type: CONSTRAINT; Schema: mofs; Owner: -
--

ALTER TABLE ONLY mofs.representations
    ADD CONSTRAINT representations_pkey PRIMARY KEY (representation_id);


--
-- Name: arc_membership arc_membership_pkey; Type: CONSTRAINT; Schema: mofs_clean; Owner: -
--

ALTER TABLE ONLY mofs_clean.arc_membership
    ADD CONSTRAINT arc_membership_pkey PRIMARY KEY (entity_id);


--
-- Name: build_info build_info_pkey; Type: CONSTRAINT; Schema: mofs_clean; Owner: -
--

ALTER TABLE ONLY mofs_clean.build_info
    ADD CONSTRAINT build_info_pkey PRIMARY KEY (key);


--
-- Name: observation_decisions observation_decisions_pkey; Type: CONSTRAINT; Schema: mofs_clean; Owner: -
--

ALTER TABLE ONLY mofs_clean.observation_decisions
    ADD CONSTRAINT observation_decisions_pkey PRIMARY KEY (observation_id);


--
-- Name: review_cases review_cases_pkey; Type: CONSTRAINT; Schema: mofs_clean; Owner: -
--

ALTER TABLE ONLY mofs_clean.review_cases
    ADD CONSTRAINT review_cases_pkey PRIMARY KEY (case_id);


--
-- Name: rules rules_pkey; Type: CONSTRAINT; Schema: mofs_clean; Owner: -
--

ALTER TABLE ONLY mofs_clean.rules
    ADD CONSTRAINT rules_pkey PRIMARY KEY (rule_id);


--
-- Name: arc_conditions arc_conditions_pkey; Type: CONSTRAINT; Schema: mofs_context; Owner: -
--

ALTER TABLE ONLY mofs_context.arc_conditions
    ADD CONSTRAINT arc_conditions_pkey PRIMARY KEY (source_file, temperature_k, component_pressure_bar);


--
-- Name: build_info build_info_pkey; Type: CONSTRAINT; Schema: mofs_context; Owner: -
--

ALTER TABLE ONLY mofs_context.build_info
    ADD CONSTRAINT build_info_pkey PRIMARY KEY (key);


--
-- Name: core_observations core_observations_pkey; Type: CONSTRAINT; Schema: mofs_context; Owner: -
--

ALTER TABLE ONLY mofs_context.core_observations
    ADD CONSTRAINT core_observations_pkey PRIMARY KEY (observation_id);


--
-- Name: assertions assertions_pkey; Type: CONSTRAINT; Schema: mofs_links; Owner: -
--

ALTER TABLE ONLY mofs_links.assertions
    ADD CONSTRAINT assertions_pkey PRIMARY KEY (assertion_id);


--
-- Name: build_info build_info_pkey; Type: CONSTRAINT; Schema: mofs_links; Owner: -
--

ALTER TABLE ONLY mofs_links.build_info
    ADD CONSTRAINT build_info_pkey PRIMARY KEY (key);


--
-- Name: campaigns campaigns_pkey; Type: CONSTRAINT; Schema: mofs_links; Owner: -
--

ALTER TABLE ONLY mofs_links.campaigns
    ADD CONSTRAINT campaigns_pkey PRIMARY KEY (campaign_id);


--
-- Name: reviewed_framework_assignments reviewed_framework_assignments_pkey; Type: CONSTRAINT; Schema: mofs_links; Owner: -
--

ALTER TABLE ONLY mofs_links.reviewed_framework_assignments
    ADD CONSTRAINT reviewed_framework_assignments_pkey PRIMARY KEY (entity_id);


--
-- Name: structure_bindings structure_bindings_pkey; Type: CONSTRAINT; Schema: mofs_links; Owner: -
--

ALTER TABLE ONLY mofs_links.structure_bindings
    ADD CONSTRAINT structure_bindings_pkey PRIMARY KEY (representation_id);


--
-- Name: area_decisions area_decisions_pkey; Type: CONSTRAINT; Schema: mofs_quality; Owner: -
--

ALTER TABLE ONLY mofs_quality.area_decisions
    ADD CONSTRAINT area_decisions_pkey PRIMARY KEY (entity_id, kind);


--
-- Name: build_info build_info_pkey; Type: CONSTRAINT; Schema: mofs_quality; Owner: -
--

ALTER TABLE ONLY mofs_quality.build_info
    ADD CONSTRAINT build_info_pkey PRIMARY KEY (key);


--
-- Name: coordinate_equivalences coordinate_equivalences_pkey; Type: CONSTRAINT; Schema: mofs_quality; Owner: -
--

ALTER TABLE ONLY mofs_quality.coordinate_equivalences
    ADD CONSTRAINT coordinate_equivalences_pkey PRIMARY KEY (left_representation, right_representation);


--
-- Name: entry_representation_candidates entry_representation_candidates_pkey; Type: CONSTRAINT; Schema: mofs_quality; Owner: -
--

ALTER TABLE ONLY mofs_quality.entry_representation_candidates
    ADD CONSTRAINT entry_representation_candidates_pkey PRIMARY KEY (entity_id);


--
-- Name: observation_overrides observation_overrides_pkey; Type: CONSTRAINT; Schema: mofs_quality; Owner: -
--

ALTER TABLE ONLY mofs_quality.observation_overrides
    ADD CONSTRAINT observation_overrides_pkey PRIMARY KEY (observation_id);


--
-- Name: point_overrides point_overrides_pkey; Type: CONSTRAINT; Schema: mofs_quality; Owner: -
--

ALTER TABLE ONLY mofs_quality.point_overrides
    ADD CONSTRAINT point_overrides_pkey PRIMARY KEY (isotherm_id, point_index, component_index);


--
-- Name: withheld_observations withheld_observations_pkey; Type: CONSTRAINT; Schema: mofs_quality; Owner: -
--

ALTER TABLE ONLY mofs_quality.withheld_observations
    ADD CONSTRAINT withheld_observations_pkey PRIMARY KEY (observation_id);


--
-- Name: csd_entries csd_entries_pkey; Type: CONSTRAINT; Schema: mofs_recovered; Owner: -
--

ALTER TABLE ONLY mofs_recovered.csd_entries
    ADD CONSTRAINT csd_entries_pkey PRIMARY KEY (refcode);


--
-- Name: fragment_outputs fragment_outputs_pkey; Type: CONSTRAINT; Schema: mofs_recovered; Owner: -
--

ALTER TABLE ONLY mofs_recovered.fragment_outputs
    ADD CONSTRAINT fragment_outputs_pkey PRIMARY KEY (group_id, role, ordinal);


--
-- Name: fragment_runs fragment_runs_pkey; Type: CONSTRAINT; Schema: mofs_recovered; Owner: -
--

ALTER TABLE ONLY mofs_recovered.fragment_runs
    ADD CONSTRAINT fragment_runs_pkey PRIMARY KEY (group_id);


--
-- Name: imports imports_pkey; Type: CONSTRAINT; Schema: mofs_recovered; Owner: -
--

ALTER TABLE ONLY mofs_recovered.imports
    ADD CONSTRAINT imports_pkey PRIMARY KEY (run_id);


--
-- Name: pore_observations pore_observations_pkey; Type: CONSTRAINT; Schema: mofs_recovered; Owner: -
--

ALTER TABLE ONLY mofs_recovered.pore_observations
    ADD CONSTRAINT pore_observations_pkey PRIMARY KEY (assertion_id);


--
-- Name: pore_observations pore_observations_refcode_source_field_key; Type: CONSTRAINT; Schema: mofs_recovered; Owner: -
--

ALTER TABLE ONLY mofs_recovered.pore_observations
    ADD CONSTRAINT pore_observations_refcode_source_field_key UNIQUE (refcode, source_field);


--
-- Name: build_info build_info_pkey; Type: CONSTRAINT; Schema: mofs_release; Owner: -
--

ALTER TABLE ONLY mofs_release.build_info
    ADD CONSTRAINT build_info_pkey PRIMARY KEY (key);


--
-- Name: decision_history decision_history_pkey; Type: CONSTRAINT; Schema: mofs_release; Owner: -
--

ALTER TABLE ONLY mofs_release.decision_history
    ADD CONSTRAINT decision_history_pkey PRIMARY KEY (decision_key);


--
-- Name: reconstruction_info reconstruction_info_pkey; Type: CONSTRAINT; Schema: mofs_release; Owner: -
--

ALTER TABLE ONLY mofs_release.reconstruction_info
    ADD CONSTRAINT reconstruction_info_pkey PRIMARY KEY (key);


--
-- Name: arc_membership arc_membership_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.arc_membership
    ADD CONSTRAINT arc_membership_pkey PRIMARY KEY (row_id);


--
-- Name: bio_labels bio_labels_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.bio_labels
    ADD CONSTRAINT bio_labels_pkey PRIMARY KEY (row_id);


--
-- Name: csd_models csd_models_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.csd_models
    ADD CONSTRAINT csd_models_pkey PRIMARY KEY (refcode);


--
-- Name: csd csd_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.csd
    ADD CONSTRAINT csd_pkey PRIMARY KEY (refcode);


--
-- Name: links links_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.links
    ADD CONSTRAINT links_pkey PRIMARY KEY (source, subject_id, target_refcode, relation, method);


--
-- Name: nist_curves nist_curves_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.nist_curves
    ADD CONSTRAINT nist_curves_pkey PRIMARY KEY (row_id);


--
-- Name: park park_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.park
    ADD CONSTRAINT park_pkey PRIMARY KEY (row_id);


--
-- Name: rows rows_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows
    ADD CONSTRAINT rows_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: rows_arc rows_arc_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows_arc
    ADD CONSTRAINT rows_arc_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: rows_bio rows_bio_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows_bio
    ADD CONSTRAINT rows_bio_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: rows_boyd rows_boyd_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows_boyd
    ADD CONSTRAINT rows_boyd_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: rows_core2019 rows_core2019_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows_core2019
    ADD CONSTRAINT rows_core2019_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: rows_core2025 rows_core2025_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows_core2025
    ADD CONSTRAINT rows_core2025_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: rows_csd rows_csd_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows_csd
    ADD CONSTRAINT rows_csd_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: rows_mofsimplify rows_mofsimplify_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows_mofsimplify
    ADD CONSTRAINT rows_mofsimplify_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: rows_mofxdb rows_mofxdb_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows_mofxdb
    ADD CONSTRAINT rows_mofxdb_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: rows_nist rows_nist_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows_nist
    ADD CONSTRAINT rows_nist_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: rows_park rows_park_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows_park
    ADD CONSTRAINT rows_park_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: rows_qmof rows_qmof_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows_qmof
    ADD CONSTRAINT rows_qmof_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: rows_synmof rows_synmof_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows_synmof
    ADD CONSTRAINT rows_synmof_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: rows_ws24 rows_ws24_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.rows_ws24
    ADD CONSTRAINT rows_ws24_pkey PRIMARY KEY (dataset, row_id);


--
-- Name: sources sources_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.sources
    ADD CONSTRAINT sources_pkey PRIMARY KEY (dataset);


--
-- Name: synmof synmof_filename_variant_key; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.synmof
    ADD CONSTRAINT synmof_filename_variant_key UNIQUE (filename, variant);


--
-- Name: synmof synmof_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.synmof
    ADD CONSTRAINT synmof_pkey PRIMARY KEY (row_id);


--
-- Name: tables tables_pkey; Type: CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.tables
    ADD CONSTRAINT tables_pkey PRIMARY KEY (table_id);


--
-- Name: core2019_topology core2019_topology_pkey; Type: CONSTRAINT; Schema: mofs_source_data; Owner: -
--

ALTER TABLE ONLY mofs_source_data.core2019_topology
    ADD CONSTRAINT core2019_topology_pkey PRIMARY KEY (row_no);


--
-- Name: imports imports_pkey; Type: CONSTRAINT; Schema: mofs_source_data; Owner: -
--

ALTER TABLE ONLY mofs_source_data.imports
    ADD CONSTRAINT imports_pkey PRIMARY KEY (source);


--
-- Name: spacegroup_numbers spacegroup_numbers_pkey; Type: CONSTRAINT; Schema: mofs_source_data; Owner: -
--

ALTER TABLE ONLY mofs_source_data.spacegroup_numbers
    ADD CONSTRAINT spacegroup_numbers_pkey PRIMARY KEY (entity_id, value);


--
-- Name: accepted_mof; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX accepted_mof ON mofs.accepted_entries USING btree (framework_id);


--
-- Name: chem_entry; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX chem_entry ON mofs.chemistry_assertions USING btree (entity_id, namespace);


--
-- Name: chem_value; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX chem_value ON mofs.chemistry_assertions USING btree (namespace, value);


--
-- Name: curve_mof; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX curve_mof ON mofs.curve_links USING btree (framework_id);


--
-- Name: element_search; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX element_search ON mofs.element_presence USING btree (element, framework_id);


--
-- Name: entries_id; Type: INDEX; Schema: mofs; Owner: -
--

CREATE UNIQUE INDEX entries_id ON mofs.entries USING btree (entity_id);


--
-- Name: entries_source; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX entries_source ON mofs.entries USING btree (source, native_key);


--
-- Name: identifiers_key; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX identifiers_key ON mofs.identifiers USING btree (key);


--
-- Name: isotherms_id; Type: INDEX; Schema: mofs; Owner: -
--

CREATE UNIQUE INDEX isotherms_id ON mofs.isotherms USING btree (id);


--
-- Name: labels_entry; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX labels_entry ON mofs.framework_labels USING btree (entity_id, property);


--
-- Name: links_mof; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX links_mof ON mofs.entry_links USING btree (framework_id);


--
-- Name: names_normalized; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX names_normalized ON mofs.names USING btree (normalized);


--
-- Name: observations_entry; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX observations_entry ON mofs.observations USING btree (entity_id, property);


--
-- Name: observations_mof; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX observations_mof ON mofs.observations USING btree (framework_id, property);


--
-- Name: observations_property; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX observations_property ON mofs.observations USING btree (property, unit, value);


--
-- Name: observations_record; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX observations_record ON mofs.observations USING btree (record_id);


--
-- Name: point_curve; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX point_curve ON mofs.adsorption_points USING btree (isotherm_id, point_index);


--
-- Name: procedures_record; Type: INDEX; Schema: mofs; Owner: -
--

CREATE UNIQUE INDEX procedures_record ON mofs.procedures USING btree (record_id);


--
-- Name: records_id; Type: INDEX; Schema: mofs; Owner: -
--

CREATE UNIQUE INDEX records_id ON mofs.records USING btree (id);


--
-- Name: records_source_position; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX records_source_position ON mofs.records USING btree (table_id, ordinal);


--
-- Name: reps_key; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX reps_key ON mofs.representations USING btree (grouping_key);


--
-- Name: reps_mof; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX reps_mof ON mofs.representations USING btree (framework_id);


--
-- Name: rl_record; Type: INDEX; Schema: mofs; Owner: -
--

CREATE UNIQUE INDEX rl_record ON mofs.record_links USING btree (record_id);


--
-- Name: rp_rep; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX rp_rep ON mofs.representation_provenance USING btree (representation_id);


--
-- Name: sf_id; Type: INDEX; Schema: mofs; Owner: -
--

CREATE UNIQUE INDEX sf_id ON mofs.structure_files USING btree (structure_id);


--
-- Name: source_tables_source_locator; Type: INDEX; Schema: mofs; Owner: -
--

CREATE INDEX source_tables_source_locator ON mofs.source_tables USING btree (source, locator);


--
-- Name: arc_membership_mof_id_idx; Type: INDEX; Schema: mofs_clean; Owner: -
--

CREATE INDEX arc_membership_mof_id_idx ON mofs_clean.arc_membership USING btree (framework_id);


--
-- Name: observation_decisions_canonical_observation_id_idx; Type: INDEX; Schema: mofs_clean; Owner: -
--

CREATE INDEX observation_decisions_canonical_observation_id_idx ON mofs_clean.observation_decisions USING btree (canonical_observation_id);


--
-- Name: core_observations_entity_id_field_idx; Type: INDEX; Schema: mofs_context; Owner: -
--

CREATE UNIQUE INDEX core_observations_entity_id_field_idx ON mofs_context.core_observations USING btree (entity_id, field);


--
-- Name: assertions_left_representation_idx; Type: INDEX; Schema: mofs_links; Owner: -
--

CREATE INDEX assertions_left_representation_idx ON mofs_links.assertions USING btree (left_representation);


--
-- Name: assertions_right_representation_idx; Type: INDEX; Schema: mofs_links; Owner: -
--

CREATE INDEX assertions_right_representation_idx ON mofs_links.assertions USING btree (right_representation);


--
-- Name: structure_bindings_mof_id_idx; Type: INDEX; Schema: mofs_links; Owner: -
--

CREATE INDEX structure_bindings_mof_id_idx ON mofs_links.structure_bindings USING btree (framework_id);


--
-- Name: recovered_fragment_raw; Type: INDEX; Schema: mofs_recovered; Owner: -
--

CREATE INDEX recovered_fragment_raw ON mofs_recovered.fragment_outputs USING hash (raw_smiles) WHERE accepted;


--
-- Name: recovered_fragment_role; Type: INDEX; Schema: mofs_recovered; Owner: -
--

CREATE INDEX recovered_fragment_role ON mofs_recovered.fragment_outputs USING btree (role) WHERE accepted;


--
-- Name: recovered_pore_mof; Type: INDEX; Schema: mofs_recovered; Owner: -
--

CREATE INDEX recovered_pore_mof ON mofs_recovered.pore_observations USING btree (framework_id);


--
-- Name: recovered_pore_search; Type: INDEX; Schema: mofs_recovered; Owner: -
--

CREATE INDEX recovered_pore_search ON mofs_recovered.pore_observations USING btree (property, value);


--
-- Name: recovered_run_mof; Type: INDEX; Schema: mofs_recovered; Owner: -
--

CREATE INDEX recovered_run_mof ON mofs_recovered.fragment_runs USING btree (framework_id);


--
-- Name: reference_index_family; Type: INDEX; Schema: mofs_release; Owner: -
--

CREATE INDEX reference_index_family ON mofs_release.reference_index USING btree (family);


--
-- Name: reference_index_full; Type: INDEX; Schema: mofs_release; Owner: -
--

CREATE INDEX reference_index_full ON mofs_release.reference_index USING btree (refcode);


--
-- Name: retained_arc_structure; Type: INDEX; Schema: mofs_reported; Owner: -
--

CREATE INDEX retained_arc_structure ON mofs_reported.arc_membership USING btree (structure_key);


--
-- Name: retained_curves_adsorbent; Type: INDEX; Schema: mofs_reported; Owner: -
--

CREATE INDEX retained_curves_adsorbent ON mofs_reported.nist_curves USING btree (adsorbent_key);


--
-- Name: retained_links_subject; Type: INDEX; Schema: mofs_reported; Owner: -
--

CREATE INDEX retained_links_subject ON mofs_reported.links USING btree (source, subject_id);


--
-- Name: retained_park_product; Type: INDEX; Schema: mofs_reported; Owner: -
--

CREATE INDEX retained_park_product ON mofs_reported.park USING btree (product_id);


--
-- Name: rows_arc_pkey; Type: INDEX ATTACH; Schema: mofs_reported; Owner: -
--

ALTER INDEX mofs_reported.rows_pkey ATTACH PARTITION mofs_reported.rows_arc_pkey;


--
-- Name: rows_bio_pkey; Type: INDEX ATTACH; Schema: mofs_reported; Owner: -
--

ALTER INDEX mofs_reported.rows_pkey ATTACH PARTITION mofs_reported.rows_bio_pkey;


--
-- Name: rows_boyd_pkey; Type: INDEX ATTACH; Schema: mofs_reported; Owner: -
--

ALTER INDEX mofs_reported.rows_pkey ATTACH PARTITION mofs_reported.rows_boyd_pkey;


--
-- Name: rows_core2019_pkey; Type: INDEX ATTACH; Schema: mofs_reported; Owner: -
--

ALTER INDEX mofs_reported.rows_pkey ATTACH PARTITION mofs_reported.rows_core2019_pkey;


--
-- Name: rows_core2025_pkey; Type: INDEX ATTACH; Schema: mofs_reported; Owner: -
--

ALTER INDEX mofs_reported.rows_pkey ATTACH PARTITION mofs_reported.rows_core2025_pkey;


--
-- Name: rows_csd_pkey; Type: INDEX ATTACH; Schema: mofs_reported; Owner: -
--

ALTER INDEX mofs_reported.rows_pkey ATTACH PARTITION mofs_reported.rows_csd_pkey;


--
-- Name: rows_mofsimplify_pkey; Type: INDEX ATTACH; Schema: mofs_reported; Owner: -
--

ALTER INDEX mofs_reported.rows_pkey ATTACH PARTITION mofs_reported.rows_mofsimplify_pkey;


--
-- Name: rows_mofxdb_pkey; Type: INDEX ATTACH; Schema: mofs_reported; Owner: -
--

ALTER INDEX mofs_reported.rows_pkey ATTACH PARTITION mofs_reported.rows_mofxdb_pkey;


--
-- Name: rows_nist_pkey; Type: INDEX ATTACH; Schema: mofs_reported; Owner: -
--

ALTER INDEX mofs_reported.rows_pkey ATTACH PARTITION mofs_reported.rows_nist_pkey;


--
-- Name: rows_park_pkey; Type: INDEX ATTACH; Schema: mofs_reported; Owner: -
--

ALTER INDEX mofs_reported.rows_pkey ATTACH PARTITION mofs_reported.rows_park_pkey;


--
-- Name: rows_qmof_pkey; Type: INDEX ATTACH; Schema: mofs_reported; Owner: -
--

ALTER INDEX mofs_reported.rows_pkey ATTACH PARTITION mofs_reported.rows_qmof_pkey;


--
-- Name: rows_synmof_pkey; Type: INDEX ATTACH; Schema: mofs_reported; Owner: -
--

ALTER INDEX mofs_reported.rows_pkey ATTACH PARTITION mofs_reported.rows_synmof_pkey;


--
-- Name: rows_ws24_pkey; Type: INDEX ATTACH; Schema: mofs_reported; Owner: -
--

ALTER INDEX mofs_reported.rows_pkey ATTACH PARTITION mofs_reported.rows_ws24_pkey;


--
-- Name: observation_decisions observation_decisions_canonical_observation_id_fkey; Type: FK CONSTRAINT; Schema: mofs_clean; Owner: -
--

ALTER TABLE ONLY mofs_clean.observation_decisions
    ADD CONSTRAINT observation_decisions_canonical_observation_id_fkey FOREIGN KEY (canonical_observation_id) REFERENCES mofs.observations(observation_id);


--
-- Name: observation_decisions observation_decisions_observation_id_fkey; Type: FK CONSTRAINT; Schema: mofs_clean; Owner: -
--

ALTER TABLE ONLY mofs_clean.observation_decisions
    ADD CONSTRAINT observation_decisions_observation_id_fkey FOREIGN KEY (observation_id) REFERENCES mofs.observations(observation_id);


--
-- Name: observation_decisions observation_decisions_rule_id_fkey; Type: FK CONSTRAINT; Schema: mofs_clean; Owner: -
--

ALTER TABLE ONLY mofs_clean.observation_decisions
    ADD CONSTRAINT observation_decisions_rule_id_fkey FOREIGN KEY (rule_id) REFERENCES mofs_clean.rules(rule_id);


--
-- Name: assertions assertions_campaign_id_fkey; Type: FK CONSTRAINT; Schema: mofs_links; Owner: -
--

ALTER TABLE ONLY mofs_links.assertions
    ADD CONSTRAINT assertions_campaign_id_fkey FOREIGN KEY (campaign_id) REFERENCES mofs_links.campaigns(campaign_id);


--
-- Name: assertions assertions_left_representation_fkey; Type: FK CONSTRAINT; Schema: mofs_links; Owner: -
--

ALTER TABLE ONLY mofs_links.assertions
    ADD CONSTRAINT assertions_left_representation_fkey FOREIGN KEY (left_representation) REFERENCES mofs_links.structure_bindings(representation_id);


--
-- Name: assertions assertions_right_representation_fkey; Type: FK CONSTRAINT; Schema: mofs_links; Owner: -
--

ALTER TABLE ONLY mofs_links.assertions
    ADD CONSTRAINT assertions_right_representation_fkey FOREIGN KEY (right_representation) REFERENCES mofs_links.structure_bindings(representation_id);


--
-- Name: reviewed_framework_assignments reviewed_framework_assignments_entity_id_fkey; Type: FK CONSTRAINT; Schema: mofs_links; Owner: -
--

ALTER TABLE ONLY mofs_links.reviewed_framework_assignments
    ADD CONSTRAINT reviewed_framework_assignments_entity_id_fkey FOREIGN KEY (entity_id) REFERENCES mofs.entries(entity_id);


--
-- Name: reviewed_framework_assignments reviewed_framework_assignments_framework_id_fkey; Type: FK CONSTRAINT; Schema: mofs_links; Owner: -
--

ALTER TABLE ONLY mofs_links.reviewed_framework_assignments
    ADD CONSTRAINT reviewed_framework_assignments_framework_id_fkey FOREIGN KEY (framework_id) REFERENCES mofs.frameworks(framework_id);


--
-- Name: structure_bindings structure_bindings_mof_id_fkey; Type: FK CONSTRAINT; Schema: mofs_links; Owner: -
--

ALTER TABLE ONLY mofs_links.structure_bindings
    ADD CONSTRAINT structure_bindings_mof_id_fkey FOREIGN KEY (framework_id) REFERENCES mofs.frameworks(framework_id);


--
-- Name: structure_bindings structure_bindings_representation_id_fkey; Type: FK CONSTRAINT; Schema: mofs_links; Owner: -
--

ALTER TABLE ONLY mofs_links.structure_bindings
    ADD CONSTRAINT structure_bindings_representation_id_fkey FOREIGN KEY (representation_id) REFERENCES mofs.representations(representation_id);


--
-- Name: csd_entries csd_entries_mof_id_fkey; Type: FK CONSTRAINT; Schema: mofs_recovered; Owner: -
--

ALTER TABLE ONLY mofs_recovered.csd_entries
    ADD CONSTRAINT csd_entries_mof_id_fkey FOREIGN KEY (framework_id) REFERENCES mofs.frameworks(framework_id);


--
-- Name: fragment_outputs fragment_outputs_group_id_fkey; Type: FK CONSTRAINT; Schema: mofs_recovered; Owner: -
--

ALTER TABLE ONLY mofs_recovered.fragment_outputs
    ADD CONSTRAINT fragment_outputs_group_id_fkey FOREIGN KEY (group_id) REFERENCES mofs_recovered.fragment_runs(group_id);


--
-- Name: fragment_runs fragment_runs_mof_id_fkey; Type: FK CONSTRAINT; Schema: mofs_recovered; Owner: -
--

ALTER TABLE ONLY mofs_recovered.fragment_runs
    ADD CONSTRAINT fragment_runs_mof_id_fkey FOREIGN KEY (framework_id) REFERENCES mofs.frameworks(framework_id);


--
-- Name: pore_observations pore_observations_mof_id_fkey; Type: FK CONSTRAINT; Schema: mofs_recovered; Owner: -
--

ALTER TABLE ONLY mofs_recovered.pore_observations
    ADD CONSTRAINT pore_observations_mof_id_fkey FOREIGN KEY (framework_id) REFERENCES mofs.frameworks(framework_id);


--
-- Name: pore_observations pore_observations_refcode_fkey; Type: FK CONSTRAINT; Schema: mofs_recovered; Owner: -
--

ALTER TABLE ONLY mofs_recovered.pore_observations
    ADD CONSTRAINT pore_observations_refcode_fkey FOREIGN KEY (refcode) REFERENCES mofs_recovered.csd_entries(refcode);


--
-- Name: csd_models csd_models_refcode_fkey; Type: FK CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.csd_models
    ADD CONSTRAINT csd_models_refcode_fkey FOREIGN KEY (refcode) REFERENCES mofs_reported.csd(refcode);


--
-- Name: park park_duplicate_of_fkey; Type: FK CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE ONLY mofs_reported.park
    ADD CONSTRAINT park_duplicate_of_fkey FOREIGN KEY (duplicate_of) REFERENCES mofs_reported.park(row_id);


--
-- Name: rows rows_base_record_id_fkey; Type: FK CONSTRAINT; Schema: mofs_reported; Owner: -
--

ALTER TABLE mofs_reported.rows
    ADD CONSTRAINT rows_base_record_id_fkey FOREIGN KEY (base_record_id) REFERENCES mofs.records(id);


--
-- PostgreSQL database dump complete
--
