-- Synthesis procedures in OntoSyn form (steps, chemical inputs with amounts, yield, paper).
-- Draft 10 Nov 2026. Run after ext.sql (it needs schema mofs_ext and the curated interface mofs_qa).
-- Rerunnable: drops and rebuilds only the syn_* tables in mofs_ext.
--   psql -X -v ON_ERROR_STOP=1 -d mofs_shared -f database/sql/synthesis.sql
--
-- What is read: mofs_qa.procedures (one row per reported procedure), its flat fields
-- (temperature_k, duration_h, yield_percent, doi) and its context_json (the provider record).
-- Park records carry a step list ("operation": name + conditions) and precursor lists
-- (M_precursor, O_precursor, S_precursor: name, amounts, sometimes formula or SMILES).
-- SynMOF records carry reaction temperature and time (one heating step), solvents, additives, counterions and
-- other chemicals (PubChem numbers or text), solvent mole ratios, and the framework metals.
-- The flat curated-1 fields are not changed, so the benchmark questions G14 and G15 are not affected.
DROP TABLE IF EXISTS mofs_ext.syn_units, mofs_ext.syn_step_names, mofs_ext.syn_steps,
  mofs_ext.syn_inputs, mofs_ext.syn_amounts, mofs_ext.syn_species, mofs_ext.syn_documents,
  mofs_ext.syn_procedure_flags, mofs_ext.syn_metals CASCADE;

-- Units as the provider writes them, after clean_unit() below, to OM units.
-- kind: temperature, time, pressure (converted to kelvin, hour, pascal: value * factor + shift),
-- or amount (kept as reported, with its OM unit). Units not in this table are kept as text only.
CREATE TABLE mofs_ext.syn_units(clean text PRIMARY KEY, kind text, factor double precision,
  shift double precision, om_unit text);
INSERT INTO mofs_ext.syn_units VALUES
 ('K','temperature',1,0,NULL), ('°C','temperature',1,273.15,NULL), ('℃','temperature',1,273.15,NULL),
 ('h','time',1,0,NULL), ('hour','time',1,0,NULL), ('hours','time',1,0,NULL),
 ('min','time',1/60.0,0,NULL), ('minute','time',1/60.0,0,NULL), ('minutes','time',1/60.0,0,NULL),
 ('s','time',1/3600.0,0,NULL), ('ms','time',1/3600000.0,0,NULL),
 ('d','time',24,0,NULL), ('day','time',24,0,NULL), ('days','time',24,0,NULL),
 ('week','time',168,0,NULL), ('weeks','time',168,0,NULL),
 ('month','time',730.5,0,NULL), ('months','time',730.5,0,NULL),
 ('year','time',8766,0,NULL), ('years','time',8766,0,NULL),
 ('atm','pressure',101325,0,NULL), ('bar','pressure',100000,0,NULL), ('mbar','pressure',100,0,NULL),
 ('µbar','pressure',0.1,0,NULL), ('Torr','pressure',133.322,0,NULL), ('mTorr','pressure',0.133322,0,NULL),
 ('Pa','pressure',1,0,NULL)
;
INSERT INTO mofs_ext.syn_units(clean,kind,om_unit)
SELECT c, 'amount', 'http://www.ontology-of-units-of-measure.org/resource/om-2/' || u FROM (VALUES
 ('mmol','millimole'), ('mol','mole'), ('µmol','micromole'), ('μmol','micromole'), ('nmol','nanomole'),
 ('g','gram'), ('mg','milligram'), ('kg','kilogram'),
 ('mL','millilitre'), ('ml','millilitre'), ('µL','microlitre'), ('µl','microlitre'), ('μL','microlitre'), ('μl','microlitre'), ('L','litre'),
 ('cm3','cubicCentimetre'),
 ('M','molePerLitre'), ('molL-','molePerLitre'), ('moll-','molePerLitre'), ('moldm-3','molePerLitre'),
 ('mmolmL-','molePerLitre'), ('mmolml-','molePerLitre'), ('l','litre'),
 ('mM','millimolePerLitre'), ('mmolL-','millimolePerLitre'), ('mmoldm-3','millimolePerLitre')) v(c,u);

-- Park writes units as 'Â°C1.0', 'mol1.0L-1.0', 'cm3.0' (exponents after each symbol, some text
-- decoded twice). clean_unit() undoes both: 'Â°C1.0' -> '°C', 'mol1.0L-1.0' -> 'molL-', 'cm3.0' -> 'cm3'.
CREATE OR REPLACE FUNCTION mofs_ext.clean_unit(u text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT regexp_replace(regexp_replace(regexp_replace(
           replace(replace(replace(u, 'Â°', '°'), 'Âµ', 'µ'), E'â\u0084\u0083', '℃'),
         '([^0-9.])1\.0', '\1', 'g'), '([A-Za-z]-?[0-9])\.0', '\1', 'g'), '^\s+|\s+$', '', 'g') $$;
-- (10 Nov evening) the exponent rule only touches a digit that follows a letter (cm3.0, dm-3.0), so a number
-- written inside a unit (mg0.05mmol: two amounts run together) is no longer damaged.

-- Numbers as Park's text mining writes them. num() reads a plain number; num_fixed() also undoes the known
-- text-mining errors, and num_note() says which fix was used (NULL = read as written):
--   '10-3'          -> 0.001   lost superscript (10^-3)          'power of ten restored'
--   '1.5×10-3'      -> 0.0015  same, with ×, x or the twice-decoded × ('Ã' + U+0097)
--   '1/12'          -> 0.0833  fraction                          'fraction'
--   '70-80', '3-4'  -> 75, 3.5 range                             'range midpoint'
--   'two', 'one'... -> 2, 1    number word                       'number word'
-- Words such as 'several' or 'few' stay unread (no number is invented).
CREATE OR REPLACE FUNCTION mofs_ext.num(v text) RETURNS double precision LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN trim(v) ~ '^-?[0-9]+(\.[0-9]+)?([eE]-?[0-9]+)?$' THEN trim(v)::double precision END $$;
CREATE OR REPLACE FUNCTION mofs_ext.num_clean(v text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT lower(regexp_replace(replace(replace(trim(v), E'\u00c3\u0097', '×'), '−', '-'), '\s+', '', 'g')) $$;
CREATE OR REPLACE FUNCTION mofs_ext.num_note(v text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN mofs_ext.num(v) IS NOT NULL THEN NULL
    WHEN mofs_ext.num_clean(v) ~ '^10-[1-9]$' THEN 'power of ten restored'
    WHEN mofs_ext.num_clean(v) ~ '^[0-9]+(\.[0-9]+)?[×x\*]10-?[0-9]{1,2}$' THEN 'power of ten restored'
    WHEN mofs_ext.num_clean(v) ~ '^[0-9]+(\.[0-9]+)?/[0-9]+(\.[0-9]+)?$' THEN 'fraction'
    WHEN mofs_ext.num_clean(v) ~ '^[0-9]+(\.[0-9]+)?-[0-9]+(\.[0-9]+)?$' THEN 'range midpoint'
    WHEN mofs_ext.num_clean(v) IN ('one','two','three','four','five','six','seven','eight','nine','ten','twelve','a','an') THEN 'number word'
  END $$;
CREATE OR REPLACE FUNCTION mofs_ext.num_fixed(v text) RETURNS double precision LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE mofs_ext.num_note(v)
    WHEN 'power of ten restored' THEN
      CASE WHEN mofs_ext.num_clean(v) ~ '^10-[1-9]$' THEN power(10::double precision, -substr(mofs_ext.num_clean(v), 4)::int)
           ELSE split_part(regexp_replace(mofs_ext.num_clean(v), '[×x\*]', '|'), '|', 1)::double precision
                * power(10::double precision, substr(split_part(regexp_replace(mofs_ext.num_clean(v), '[×x\*]', '|'), '|', 2), 3)::int) END
    WHEN 'fraction' THEN split_part(mofs_ext.num_clean(v), '/', 1)::double precision / nullif(split_part(mofs_ext.num_clean(v), '/', 2)::double precision, 0)
    WHEN 'range midpoint' THEN CASE WHEN split_part(mofs_ext.num_clean(v), '-', 1)::double precision < split_part(mofs_ext.num_clean(v), '-', 2)::double precision
                                    THEN (split_part(mofs_ext.num_clean(v), '-', 1)::double precision + split_part(mofs_ext.num_clean(v), '-', 2)::double precision) / 2 END
    WHEN 'number word' THEN coalesce(array_position(ARRAY['one','two','three','four','five','six','seven','eight','nine','ten','eleven','twelve'], mofs_ext.num_clean(v)), 1)::double precision
    ELSE mofs_ext.num(v) END $$;

-- Reported step name -> OntoSyn step class. The reported name is kept as the step's label.
-- wait and store are OntoSyn Stir steps with isWait true (OntoSyn models waiting this way).
-- Names with no OntoSyn counterpart stay plain SynthesisStep.
CREATE TABLE mofs_ext.syn_step_names(reported text PRIMARY KEY, step_class text NOT NULL, is_wait boolean);
INSERT INTO mofs_ext.syn_step_names VALUES
 ('heat','HeatChill',NULL), ('cool','HeatChill',NULL), ('stir','Stir',false),
 ('wait','Stir',true), ('store','Stir',true), ('wash','Filter',NULL), ('filter','Filter',NULL),
 ('dry','Dry',NULL), ('dehydrate','Dry',NULL), ('dissolve','Dissolve',NULL),
 ('evaporate','Evaporate',NULL), ('crystallize','Crystallize',NULL), ('sonicate','Sonicate',NULL),
 ('purify','Separate',NULL);

CREATE TEMP TABLE syn_ctx AS
SELECT p.record_id, p.source, p.temperature_k, p.duration_h, p.yield_percent, p.doi, p.flags,
       CASE WHEN pg_input_is_valid(p.context_json, 'jsonb') THEN p.context_json::jsonb END AS j
FROM mofs_qa.procedures p;

-- Steps. One row per reported step (Park), with its first temperature, time and pressure
-- converted to kelvin, hours and pascal. Procedures with no step list but a reported temperature
-- or time (all of SynMOF, some Park) get one HeatChill step from the flat fields (origin
-- 'reaction condition'): the temperature they report is the heating (reaction) temperature.
CREATE TABLE mofs_ext.syn_steps AS
WITH ops AS (
  SELECT c.record_id, o.ord::int AS step_order, o.op
  FROM syn_ctx c, jsonb_array_elements(c.j->'operation') WITH ORDINALITY o(op, ord)
  WHERE jsonb_typeof(c.j->'operation') = 'array' AND jsonb_typeof(o.op) = 'object'),
cond AS (
  SELECT ops.record_id, ops.step_order, x.cond->>'Property' AS property,
         mofs_ext.num_fixed(x.cond->>'Value') AS value, mofs_ext.num_note(x.cond->>'Value') AS note,
         mofs_ext.clean_unit(x.cond->>'Unit') AS unit, x.cond->>'Value' AS reported, x.n
  FROM ops, jsonb_array_elements(CASE WHEN jsonb_typeof(ops.op->'condition') = 'array'
                                      THEN ops.op->'condition' ELSE '[]'::jsonb END) WITH ORDINALITY x(cond, n)),
-- Temperatures that cannot be a step temperature (checked by hand on Titikarn's full Park table, 10 Nov):
--   at most 20 'K' (1, 2, 5, 10 K, mostly on cool steps): a heating or cooling rate (K per minute), not a temperature
--   20 to 150 K, other than liquid nitrogen (77 K): unit doubtful (40 'K' on sonicate steps, 100 'K' ...)
-- Their number is left out; the reported text and the reason stay. Liquid nitrogen (77 K, -196 °C) and
-- calcination or pyrolysis above 500 °C are real reported values and are kept, with a note.
conv0 AS (
  SELECT cond.*, value * u.factor + u.shift AS si0
  FROM cond JOIN mofs_ext.syn_units u ON u.clean = cond.unit
  WHERE value IS NOT NULL AND u.kind = lower(cond.property)),
conv AS (
  SELECT DISTINCT ON (record_id, step_order, property) record_id, step_order, property,
         CASE WHEN property = 'Temperature' AND unit = 'K' AND value <= 20 THEN NULL
              WHEN property = 'Temperature' AND si0 > 20 AND si0 < 150 AND abs(si0 - 77) > 4 THEN NULL
              ELSE si0 END AS si,
         concat_ws('; ', note,
           CASE WHEN property = 'Temperature' AND unit = 'K' AND value <= 20 THEN 'likely a heating or cooling rate, not a temperature'
                WHEN property = 'Temperature' AND si0 > 20 AND si0 < 150 AND abs(si0 - 77) > 4 THEN 'unit doubtful, below 150 K'
                WHEN property = 'Temperature' AND abs(si0 - 77) <= 4 THEN 'liquid nitrogen'
                WHEN property = 'Temperature' AND si0 > 773.15 THEN 'above 500 °C, calcination or pyrolysis' END) AS note,
         reported || ' ' || coalesce(unit, '') AS reported
  FROM conv0
  ORDER BY record_id, step_order, property, n)
SELECT ops.record_id || ':' || ops.step_order AS step_id, ops.record_id, ops.step_order,
       nullif(lower(trim(ops.op->>'name')), '') AS reported_name,
       coalesce(n.step_class, 'SynthesisStep') AS step_class, n.is_wait,
       t.si AS temperature_k, d.si AS duration_h, pr.si AS pressure_pa,
       'reported step list'::text AS origin,
       nullif(concat_ws(' | ', 'temperature ' || t.reported || nullif(' (' || nullif(t.note, '') || ')', ' ()'),
                               CASE WHEN nullif(d.note, '') IS NOT NULL THEN 'time ' || d.reported || ' (' || d.note || ')' END,
                               CASE WHEN nullif(pr.note, '') IS NOT NULL THEN 'pressure ' || pr.reported || ' (' || pr.note || ')' END), '') AS condition_note
FROM ops
LEFT JOIN mofs_ext.syn_step_names n ON n.reported = lower(trim(ops.op->>'name'))
LEFT JOIN conv t ON t.record_id = ops.record_id AND t.step_order = ops.step_order AND t.property = 'Temperature'
LEFT JOIN conv d ON d.record_id = ops.record_id AND d.step_order = ops.step_order AND d.property = 'Time'
LEFT JOIN conv pr ON pr.record_id = ops.record_id AND pr.step_order = ops.step_order AND pr.property = 'Pressure'
UNION ALL
SELECT c.record_id || ':1', c.record_id, 1, NULL, 'HeatChill', NULL, c.temperature_k, c.duration_h, NULL,
       'reaction condition', NULL
FROM syn_ctx c
WHERE (c.temperature_k IS NOT NULL OR c.duration_h IS NOT NULL)
  AND NOT coalesce(jsonb_typeof(c.j->'operation') = 'array' AND jsonb_array_length(c.j->'operation') > 0, false);
UPDATE mofs_ext.syn_steps SET condition_note = NULL WHERE condition_note IS NOT NULL AND condition_note !~ '\(';
ALTER TABLE mofs_ext.syn_steps ADD PRIMARY KEY (step_id);
CREATE INDEX ON mofs_ext.syn_steps(record_id);

-- SynMOF names solvents, additives and other chemicals by PubChem compound number (CID, e.g. 962 = water,
-- 6228 = DMF), sometimes written with '.0'. Names, formulas and SMILES for those numbers come from PubChem through
-- ontology/reference/pubchem_cids.csv (made by fetch_pubchem_cids.py, public PubChem data); without the file the
-- species is labelled 'PubChem CID n' and keeps its number.
DROP TABLE IF EXISTS mofs_ext.pubchem_names;
CREATE TABLE mofs_ext.pubchem_names(cid int PRIMARY KEY, title text, formula text, smiles text);
\set have_cids `test -f ontology/reference/pubchem_cids.csv && echo 1 || echo 0`
\if :have_cids
\copy mofs_ext.pubchem_names FROM 'ontology/reference/pubchem_cids.csv' WITH (FORMAT csv, HEADER true)
\endif

-- Chemical inputs: one row per precursor in M_precursor (metal), O_precursor (organic),
-- S_precursor (solvent) as the provider assigned them. Species are shared across procedures by
-- their reported name, lower-cased (no further name matching: 'DMF' and
-- 'N,N-dimethylformamide' stay two species).
CREATE TABLE mofs_ext.syn_inputs AS
SELECT c.record_id || ':' || r.code || ':' || x.n AS input_id, c.record_id, r.role, x.n::int AS input_order,
       trim(x.p->>'name') AS name, md5(lower(trim(x.p->>'name'))) AS species_key,
       nullif(trim(x.p->>'formula'), '') AS formula, nullif(trim(x.p->>'smiles'), '') AS smiles, x.p,
       NULL::int AS pubchem_cid
FROM syn_ctx c
CROSS JOIN (VALUES ('M_precursor','metal','metal precursor'), ('O_precursor','organic','organic precursor'),
                   ('S_precursor','solvent','solvent')) r(key, code, role)
CROSS JOIN LATERAL jsonb_array_elements(CASE WHEN jsonb_typeof(c.j->r.key) = 'array'
                                             THEN c.j->r.key ELSE '[]'::jsonb END) WITH ORDINALITY x(p, n)
WHERE jsonb_typeof(x.p) = 'object' AND nullif(trim(x.p->>'name'), '') IS NOT NULL
UNION ALL
-- SynMOF (added 10 Nov evening): solvent1-5, additive1-5, counterions1-5 and other1-8 name the chemicals of
-- the reported synthesis. A whole number is a PubChem CID (above); other values count if they hold a letter and
-- are not a blank marker ('nan', 'none', 'unknown'); SynMOF's solvent mole ratios (sol_molratio1-5) become the
-- solvents' amounts below. Counterions are written as text ('no3', 'cl').
SELECT c.record_id || ':' || r.code || ':' || x.n, c.record_id, r.role, x.n::int,
       CASE WHEN v.cid IS NOT NULL THEN coalesce(pn.title, 'PubChem CID ' || v.cid) ELSE v.t END,
       CASE WHEN v.cid IS NOT NULL THEN md5('pubchem:' || v.cid) ELSE md5(lower(v.t)) END, pn.formula, pn.smiles,
       CASE WHEN r.key = 'solvent' AND mofs_ext.num(c.j->>('sol_molratio' || x.n)) > 0
            THEN jsonb_build_object('composition', jsonb_build_array(jsonb_build_array(c.j->>('sol_molratio' || x.n), 'mole ratio')))
            ELSE '{}'::jsonb END,
       v.cid
FROM syn_ctx c
CROSS JOIN (VALUES ('solvent','solvent','solvent',5), ('additive','additive','additive',5),
                   ('counterions','counterion','counterion',5), ('other','other','other chemical',8)) r(key, code, role, k)
CROSS JOIN LATERAL generate_series(1, r.k) x(n)
CROSS JOIN LATERAL (SELECT trim(c.j->>(r.key || x.n)) AS t,
                           CASE WHEN r.key <> 'counterions' AND trim(c.j->>(r.key || x.n)) ~ '^[1-9][0-9]*(\.0+)?$'
                                THEN split_part(trim(c.j->>(r.key || x.n)), '.', 1)::int END AS cid) v
LEFT JOIN mofs_ext.pubchem_names pn ON pn.cid = v.cid
WHERE c.source = 'synmof' AND (v.cid IS NOT NULL OR (v.t ~ '[A-Za-z]'
  AND lower(v.t) NOT IN ('nan', 'none', 'null', 'n/a', 'na', '-', 'unknown')));
ALTER TABLE mofs_ext.syn_inputs ADD PRIMARY KEY (input_id);
CREATE INDEX ON mofs_ext.syn_inputs(record_id);

-- Amounts of each input, as reported (unit unchanged; OM unit where known; the number read with num_fixed()).
-- Park sometimes runs two amounts together in the unit ('0.2' + 'mg0.05mmol' = 0.2 mg and 0.05 mmol;
-- 'ml0.04M' = a volume of a 0.04 M solution): the unit is split, and the second amount gets its own row.
CREATE TABLE mofs_ext.syn_amounts AS
WITH a AS (
  SELECT i.input_id, a.n::int AS n, a.v->>0 AS reported_value, mofs_ext.clean_unit(a.v->>1) AS unit0
  FROM mofs_ext.syn_inputs i
  CROSS JOIN LATERAL jsonb_array_elements(CASE WHEN jsonb_typeof(i.p->'composition') = 'array'
                                               THEN i.p->'composition' ELSE '[]'::jsonb END) WITH ORDINALITY a(v, n)
  WHERE jsonb_typeof(a.v) = 'array'),
s AS (
  SELECT a.*, regexp_match(unit0, '^([A-Za-zµμ]+)([0-9]*\.?[0-9]+)([A-Za-zµμ%][A-Za-zµμ%-]*)$') AS m FROM a),
rows AS (
  SELECT input_id, n AS amount_order, reported_value, coalesce(m[1], unit0) AS unit,
         mofs_ext.num_fixed(reported_value) AS value,
         concat_ws('; ', mofs_ext.num_note(reported_value), CASE WHEN m IS NOT NULL THEN 'unit split: two amounts written together' END) AS note
  FROM s
  UNION ALL
  SELECT input_id, n + 100, m[2], m[3], m[2]::double precision, 'second amount taken from the unit text'
  FROM s WHERE m IS NOT NULL)
SELECT r.input_id || ':' || r.amount_order AS amount_id, r.input_id, r.amount_order, r.value, r.unit,
       coalesce(u.om_unit, CASE WHEN r.unit = 'mole ratio' THEN 'http://www.ontology-of-units-of-measure.org/resource/om-2/one' END) AS om_unit,
       r.reported_value, nullif(r.note, '') AS note
FROM rows r
LEFT JOIN mofs_ext.syn_units u ON u.clean = r.unit AND u.kind = 'amount'
WHERE r.value IS NOT NULL;
ALTER TABLE mofs_ext.syn_amounts ADD PRIMARY KEY (amount_id);
ALTER TABLE mofs_ext.syn_inputs DROP COLUMN p;

CREATE TABLE mofs_ext.syn_species AS
SELECT DISTINCT ON (species_key) species_key, lower(name) AS label, pubchem_cid FROM mofs_ext.syn_inputs ORDER BY species_key, pubchem_cid;
ALTER TABLE mofs_ext.syn_species ADD PRIMARY KEY (species_key);

-- Procedure-level flags (the procedure itself is kept). The two Park flags read the release's own rules
-- (database_workflow, Park rules and interpretation/normalization.py), so each has one definition:
--   likely_ligand_synthesis: no metal detected in the metal precursors (release flag
--     no_metal_detected_in_metal_precursors): most likely the synthesis of a linker, not of a framework
--   product_name_usable: false when the release flags the name as not a global identifier (name_not_a_global_identifier:
--     too short or long, no letter, a generic word such as 'compound' or 'MOF', or a spreadsheet date such as '01-Mar');
--     the product link to the framework is unaffected
-- The release leaves out Park rows that repeat an earlier row, so no duplicate flag is needed.
-- SynMOF: the framework metals (metal_ele1-5 with oxidation state metal_os1-5) and SynMOF's DISORDER flag.
CREATE TABLE mofs_ext.syn_procedure_flags AS
SELECT c.record_id, c.source,
       CASE WHEN c.source = 'park' THEN coalesce(c.flags ? 'no_metal_detected_in_metal_precursors', false) END AS likely_ligand_synthesis,
       CASE WHEN c.source = 'park' THEN NOT coalesce(c.flags ? 'name_not_a_global_identifier', false) END AS product_name_usable,
       CASE WHEN c.source = 'synmof' THEN nullif(nullif(lower(trim(c.j->>'DISORDER')), 'nan'), '') END AS synmof_disorder
FROM syn_ctx c;
ALTER TABLE mofs_ext.syn_procedure_flags ADD PRIMARY KEY (record_id);

CREATE TABLE mofs_ext.syn_metals AS
SELECT c.record_id || ':' || x.n AS metal_id, c.record_id, x.n AS metal_order, trim(c.j->>('metal_ele' || x.n)) AS element,
       mofs_ext.num(c.j->>('metal_os' || x.n))::int AS oxidation_state
FROM syn_ctx c CROSS JOIN generate_series(1, 5) x(n)
WHERE c.source = 'synmof' AND trim(c.j->>('metal_ele' || x.n)) ~ '^[A-Z][a-z]?$';
ALTER TABLE mofs_ext.syn_metals ADD PRIMARY KEY (metal_id);

-- Papers, shared by DOI with the structure records and isotherm curves that cite them (extensions.sql, part K).
CREATE TABLE mofs_ext.syn_documents AS
SELECT record_id, md5(mofs_ext.doi_key(doi)) AS document_key, mofs_ext.doi_key(doi) AS doi
FROM syn_ctx WHERE mofs_ext.doi_key(doi) IS NOT NULL;
ALTER TABLE mofs_ext.syn_documents ADD PRIMARY KEY (record_id);

ANALYZE mofs_ext.syn_steps; ANALYZE mofs_ext.syn_inputs; ANALYZE mofs_ext.syn_amounts;
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mofs_qa_reader') THEN
    GRANT USAGE ON SCHEMA mofs_ext TO mofs_qa_reader;
    GRANT SELECT ON ALL TABLES IN SCHEMA mofs_ext TO mofs_qa_reader;
  END IF;
END $$;

-- Checks printed at the end (counts and labels only).
SELECT source, count(*) AS procedures, count(*) FILTER (WHERE j IS NOT NULL) AS with_json,
       count(*) FILTER (WHERE jsonb_typeof(j->'operation') = 'array') AS with_step_list,
       count(*) FILTER (WHERE jsonb_typeof(j->'M_precursor') = 'array' OR jsonb_typeof(j->'O_precursor') = 'array'
                        OR jsonb_typeof(j->'S_precursor') = 'array') AS with_precursor_lists
FROM syn_ctx GROUP BY source ORDER BY source;
SELECT c.source, k AS context_key, count(*) AS procedures
FROM syn_ctx c, jsonb_object_keys(CASE WHEN jsonb_typeof(c.j) = 'object' THEN c.j ELSE '{}'::jsonb END) k
GROUP BY 1, 2 ORDER BY 1, 3 DESC, 2;
SELECT p.source, s.origin, s.step_class, count(*) AS steps, count(s.temperature_k) AS with_temperature,
       count(s.duration_h) AS with_time, count(s.pressure_pa) AS with_pressure
FROM mofs_ext.syn_steps s JOIN mofs_qa.procedures p ON p.record_id = s.record_id
GROUP BY 1, 2, 3 ORDER BY 1, 2, 4 DESC;
SELECT p.source, i.role, count(*) AS inputs, count(DISTINCT i.species_key) AS species,
       count(i.formula) AS with_formula, count(i.smiles) AS with_smiles
FROM mofs_ext.syn_inputs i JOIN mofs_qa.procedures p ON p.record_id = i.record_id
GROUP BY 1, 2 ORDER BY 1, 2;
SELECT 'step' AS what, regexp_replace(part, '^[^(]*\((.*)\)$', '\1') AS fix_or_flag, count(*)
FROM mofs_ext.syn_steps, regexp_split_to_table(condition_note, ' \| ') part WHERE condition_note IS NOT NULL GROUP BY 1, 2
UNION ALL SELECT 'amount', note, count(*) FROM mofs_ext.syn_amounts WHERE note IS NOT NULL GROUP BY 1, 2
UNION ALL SELECT 'procedure', 'likely ligand synthesis', count(*) FROM mofs_ext.syn_procedure_flags WHERE likely_ligand_synthesis
UNION ALL SELECT 'procedure', 'product name not usable (not a global identifier)', count(*) FROM mofs_ext.syn_procedure_flags WHERE NOT product_name_usable
UNION ALL SELECT 'synmof', 'records with framework metals', count(DISTINCT record_id) FROM mofs_ext.syn_metals
UNION ALL SELECT 'synmof', 'PubChem numbers used', count(DISTINCT pubchem_cid) FROM mofs_ext.syn_inputs
UNION ALL SELECT 'synmof', 'PubChem numbers with a name from pubchem_cids.csv', count(DISTINCT i.pubchem_cid) FROM mofs_ext.syn_inputs i JOIN mofs_ext.pubchem_names n ON n.cid = i.pubchem_cid
ORDER BY 1, 3 DESC;
SELECT unit AS amount_unit_without_om_unit, count(*) AS amounts FROM mofs_ext.syn_amounts
WHERE om_unit IS NULL GROUP BY 1 ORDER BY 2 DESC;
-- Park: does the flat temperature_k equal one of the step temperatures (expected for most rows)?
SELECT count(*) AS park_with_temperature,
       count(*) FILTER (WHERE EXISTS (SELECT 1 FROM mofs_ext.syn_steps s WHERE s.record_id = p.record_id
                                      AND abs(s.temperature_k - p.temperature_k) < 0.5)) AS equal_to_a_step_temperature
FROM mofs_qa.procedures p WHERE p.source = 'park' AND p.temperature_k IS NOT NULL;
