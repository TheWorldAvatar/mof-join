-- Lean open copy, step 2: copies the open rows of mofs_frameworks into mofs_open, whose tables exist empty (step 1).
-- Runs ON mofs_frameworks and only reads it (it writes temporary tables of its own session only).
-- The rules are those of open_copy_filter.sql: rows of protected entries, records and structures stay out, the
-- coordinates of protected structures and the CSD formula, DOI, synonyms and metals are left empty.
-- Prints table names and row counts only. Called by make_open_copy_lean.sh, which sets the psql variables
--   dst          target database (mofs_open)
--   work         folder for the generated copy script
--   exp_csd, exp_core, exp_open   expected counts of the joined database (83261, 9828, 2737)
--   count_only   true = do not copy, only count what would be kept (used by size_report.sh for an estimate)
\set ON_ERROR_STOP 1
\pset footer off
SELECT set_config('open.dst', :'dst', false) AS a,
       set_config('open.exp', :'exp_csd' || ',' || :'exp_core' || ',' || :'exp_open', false) AS b \gset _
BEGIN ISOLATION LEVEL REPEATABLE READ;
SET LOCAL statement_timeout = 0;
DO $$ BEGIN
  IF current_setting('open.dst') IN ('mofs_frameworks','mofs_shared','mofs') OR current_setting('open.dst') = current_database() THEN
    RAISE EXCEPTION 'refusing to copy into %: the target must be a new database', current_setting('open.dst'); END IF;
END $$;

-- 1. the protected entries, records and structures (as in open_copy_filter.sql)
CREATE TEMP TABLE lic_core ON COMMIT DROP AS
  SELECT DISTINCT a.record_id, a.representation_id, a.source_key FROM mofs.core2025_import_audit a WHERE a.origin = 'csd';
CREATE TEMP TABLE lic_ent ON COMMIT DROP AS
  SELECT entity_id AS id FROM mofs.entries WHERE source = 'csd'
  UNION SELECT l.entity_id FROM mofs.record_links l JOIN lic_core c ON c.record_id = l.record_id
        JOIN mofs.entries e ON e.entity_id = l.entity_id AND e.source = 'core2025'
  UNION SELECT e.entity_id FROM mofs.entries e JOIN lic_core c ON c.source_key = e.native_key WHERE e.source = 'core2025';
CREATE TEMP TABLE lic_rec ON COMMIT DROP AS
  SELECT record_id AS id FROM mofs.record_links WHERE entity_id IN (SELECT id FROM lic_ent)
  UNION SELECT r.id FROM mofs.records r JOIN mofs.source_tables t ON t.id = r.table_id WHERE t.source = 'csd'
  UNION SELECT record_id FROM lic_core WHERE record_id IS NOT NULL;
CREATE TEMP TABLE lic_rep ON COMMIT DROP AS
  SELECT representation_id AS id FROM mofs.representation_provenance WHERE source = 'csd'
  UNION SELECT p.representation_id FROM mofs.representation_provenance p JOIN lic_core c ON c.source_key = p.source_key
        WHERE p.source = 'core2025'
  UNION SELECT representation_id FROM lic_core WHERE representation_id IS NOT NULL;
-- source files of protected structures: their fragment (MOFid) runs stay out
CREATE TEMP TABLE lic_sha ON COMMIT DROP AS
  SELECT DISTINCT r.source_sha256 AS id FROM mofs.representations r JOIN lic_rep l ON l.id = r.representation_id
  WHERE r.source_sha256 IS NOT NULL;
CREATE INDEX ON lic_ent(id); CREATE INDEX ON lic_rec(id); CREATE INDEX ON lic_rep(id); CREATE INDEX ON lic_sha(id);
ANALYZE lic_ent; ANALYZE lic_rec; ANALYZE lic_rep; ANALYZE lic_sha;

DO $$ DECLARE n_csd bigint; n_core bigint; n_open bigint; e text[] := string_to_array(current_setting('open.exp'), ','); BEGIN
  SELECT count(*) INTO n_csd FROM mofs.entries WHERE source='csd' AND entity_id IN (SELECT id FROM lic_ent);
  SELECT count(*) INTO n_core FROM mofs.entries WHERE source='core2025' AND entity_id IN (SELECT id FROM lic_ent);
  SELECT count(*) INTO n_open FROM mofs.entries WHERE source='core2025' AND entity_id NOT IN (SELECT id FROM lic_ent);
  RAISE NOTICE 'protected entries: csd %, core2025 % (open core2025 kept: %)', n_csd, n_core, n_open;
  IF n_csd <> e[1]::bigint OR n_core <> e[2]::bigint OR n_open <> e[3]::bigint THEN
    RAISE EXCEPTION 'unexpected counts (expected csd %, core2025 %, open %): nothing copied', e[1], e[2], e[3]; END IF;
END $$;
SELECT 'protected records' what, count(*) n FROM lic_rec UNION ALL SELECT 'protected structures', count(*) FROM lic_rep;

-- 2. tables kept whole (identities and links), as in open_copy_filter.sql
CREATE TEMP TABLE keep_tables(t text PRIMARY KEY) ON COMMIT DROP;
INSERT INTO keep_tables VALUES
 ('mofs.entries'),('mofs.accepted_entries'),('mofs.entry_links'),('mofs.representations'),
 ('mofs.representation_provenance'),('mofs.core2025_import_audit'),('mofs.excluded_representations'),
 ('mofs_links.structure_bindings'),('mofs_links.reviewed_framework_assignments'),
 ('mofs_quality.entry_representation_candidates'),('mofs.source_policies'),('mofs.source_releases'),
 ('mofs.source_tables'),('mofs.observation_exclusions'),('mofs_source_data.imports'),('mofs_reported.links'),
 ('mofs_reported.csd'),('mofs_reported.sources'),('mofs_reported.tables');

-- 3. the rule columns of every other table (as in open_copy_filter.sql: an entry, record or structure column, or source)
CREATE TEMP TABLE copy_rule ON COMMIT DROP AS
  SELECT k.table_schema::text s, k.table_name::text t, k.column_name::text col,
         CASE WHEN k.column_name = 'entity_id' THEN 'lic_ent'
              WHEN k.column_name IN ('record_id','base_record_id') THEN 'lic_rec'
              WHEN k.column_name = 'representation_id' THEN 'lic_rep'
              WHEN k.column_name = 'source' THEN 'csd' END AS rule
  FROM information_schema.columns k JOIN information_schema.tables b USING (table_schema, table_name)
  WHERE b.table_type = 'BASE TABLE' AND k.table_schema NOT IN ('pg_catalog','information_schema','mofs_qa')
    AND k.table_schema NOT LIKE 'pg\_%'
    AND k.column_name IN ('entity_id','record_id','base_record_id','representation_id','source')
    AND (k.table_schema||'.'||k.table_name) NOT IN (SELECT t FROM keep_tables)
    AND NOT (k.column_name = 'representation_id' AND EXISTS (SELECT 1 FROM information_schema.columns e
             WHERE e.table_schema = k.table_schema AND e.table_name = k.table_name AND e.column_name = 'entity_id'));

-- 4. tables with rules of their own (section 4 of open_copy_filter.sql). p = the protected row joined in.
CREATE TEMP TABLE special(s text, t text, extra text, joins text, PRIMARY KEY (s, t)) ON COMMIT DROP;
INSERT INTO special VALUES
 ('mofs','records',                     'NOT EXISTS (SELECT 1 FROM lic_rec l WHERE l.id = x.id)', NULL),
 ('mofs_reported','rows_csd',           'false', NULL),
 ('mofs_reported','csd_models',         'false', NULL),
 ('mofs_recovered','pore_observations', 'false', NULL),
 ('mofs_recovered','fragment_runs',     'NOT EXISTS (SELECT 1 FROM lic_sha l WHERE l.id = x.source_sha256)', NULL),
 ('mofs_recovered','fragment_outputs',  'EXISTS (SELECT 1 FROM kept_groups g WHERE g.id = x.group_id)', NULL),
 ('mofs','representations',             NULL, 'LEFT JOIN lic_rep p ON p.id = x.representation_id'),
 ('mofs','entries',                     NULL, 'LEFT JOIN lic_ent p ON p.id = x.entity_id'),
 ('mofs','representation_provenance',   NULL, 'LEFT JOIN lic_rep p ON p.id = x.representation_id'),
 ('mofs_reported','csd',                NULL, NULL),
 ('mofs_recovered','csd_entries',       NULL, NULL);
-- column values replaced; emptied = true when the new value carries nothing (counted by the estimate)
CREATE TEMP TABLE override(s text, t text, col text, expr text, emptied boolean, PRIMARY KEY (s, t, col)) ON COMMIT DROP;
INSERT INTO override VALUES
 ('mofs','representations','coordinate_payload','CASE WHEN p.id IS NULL THEN x.coordinate_payload END', true),
 ('mofs','representations','sites',             'CASE WHEN p.id IS NULL THEN x.sites END', true),
 ('mofs','representations','composition_json',  'CASE WHEN p.id IS NULL THEN x.composition_json END', true),
 ('mofs','representations','volume_a3',         'CASE WHEN p.id IS NULL THEN x.volume_a3 END', true),
 ('mofs','representations','density_g_cm3',     'CASE WHEN p.id IS NULL THEN x.density_g_cm3 END', true),
 ('mofs','representations','raw_locator',       'CASE WHEN p.id IS NULL THEN x.raw_locator END', true),
 ('mofs','entries','display_name',              'CASE WHEN p.id IS NULL THEN x.display_name ELSE x.native_key END', false),
 ('mofs','representation_provenance','evidence','CASE WHEN p.id IS NULL THEN x.evidence END', true),
 -- refcodes stay; synonyms, metals and payload are NOT NULL columns, so they become empty JSON instead of NULL
 ('mofs_reported','csd','formula',   'NULL', true),
 ('mofs_reported','csd','paper_doi', 'NULL', true),
 ('mofs_reported','csd','synonyms',  '''[]''', true),
 ('mofs_reported','csd','metals',    '''[]''', true),
 ('mofs_recovered','csd_entries','payload', '''{}''', true);

-- 5. the tables to copy: every table with rows (partitions one by one), all schemas but the query interface
--    (mofs_qa) and the extension (mofs_ext), which stack.py rebuilds, and the copies of earlier work
CREATE TEMP TABLE copy_tab ON COMMIT DROP AS
  SELECT c.oid, n.nspname::text s, c.relname::text t
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE c.relkind = 'r' AND n.nspname NOT IN ('pg_catalog','information_schema','mofs_qa','mofs_ext','frozen_1027','twa_audit')
    AND n.nspname NOT LIKE 'pg\_%'
    AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype = 'e');

DO $$ DECLARE m text; BEGIN
  SELECT string_agg(x, ', ') INTO m FROM (
    SELECT s||'.'||t x FROM special EXCEPT SELECT s||'.'||t FROM copy_tab
    UNION SELECT o.s||'.'||o.t||'.'||o.col FROM override o WHERE NOT EXISTS (SELECT 1 FROM information_schema.columns k
      WHERE k.table_schema = o.s AND k.table_name = o.t AND k.column_name = o.col)) q;
  IF m IS NOT NULL THEN RAISE EXCEPTION 'tables or columns of the rules not found: %. Nothing copied.', m; END IF;
  SELECT string_agg(s||'.'||t, ', ') INTO m FROM copy_tab
    WHERE (s||t) ~ '[^a-z0-9_]' OR EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = copy_tab.oid AND a.attnum > 0
                                           AND a.attname ~ '[''"$`\\]');
  IF m IS NOT NULL THEN RAISE EXCEPTION 'names this script cannot pass to the shell: %', m; END IF;
END $$;

CREATE FUNCTION pg_temp.keep_where(ps text, pt text) RETURNS text LANGUAGE sql STABLE AS $f$
  SELECT concat_ws(' AND ',
    (SELECT string_agg(CASE WHEN r.rule = 'csd' THEN format('(x.%I::text = %L) IS NOT TRUE', r.col, 'csd')
                            ELSE format('NOT EXISTS (SELECT 1 FROM %I l WHERE l.id = x.%I)', r.rule, r.col) END,
                       ' AND ' ORDER BY r.col) FROM copy_rule r WHERE r.s = ps AND r.t = pt),
    (SELECT extra FROM special WHERE s = ps AND t = pt), 'true') $f$;
CREATE FUNCTION pg_temp.from_sql(ps text, pt text) RETURNS text LANGUAGE sql STABLE AS $f$
  SELECT format('%I.%I x %s', ps, pt, coalesce((SELECT joins FROM special WHERE s = ps AND t = pt), '')) $f$;
CREATE FUNCTION pg_temp.select_list(rel oid, ps text, pt text) RETURNS text LANGUAGE sql STABLE AS $f$
  SELECT string_agg(CASE WHEN o.expr IS NULL THEN format('x.%I', a.attname)
                         ELSE format('(%s)::%s', o.expr, format_type(a.atttypid, a.atttypmod)) END, ', ' ORDER BY a.attnum)
  FROM pg_attribute a LEFT JOIN override o ON o.s = ps AND o.t = pt AND o.col = a.attname
  WHERE a.attrelid = rel AND a.attnum > 0 AND NOT a.attisdropped AND a.attgenerated = '' $f$;
CREATE FUNCTION pg_temp.column_list(rel oid) RETURNS text LANGUAGE sql STABLE AS $f$
  SELECT string_agg(quote_ident(a.attname), ',' ORDER BY a.attnum) FROM pg_attribute a
  WHERE a.attrelid = rel AND a.attnum > 0 AND NOT a.attisdropped AND a.attgenerated = '' $f$;

-- fragment outputs stay only for the runs that stay
DO $$ BEGIN
  EXECUTE format('CREATE TEMP TABLE kept_groups ON COMMIT DROP AS SELECT DISTINCT x.group_id AS id FROM %s WHERE %s',
                 pg_temp.from_sql('mofs_recovered','fragment_runs'), pg_temp.keep_where('mofs_recovered','fragment_runs'));
  CREATE INDEX ON kept_groups(id); ANALYZE kept_groups;
END $$;

\if :count_only
-- estimate only: rows kept and bytes emptied per table, nothing copied
CREATE TEMP TABLE estimate(tab text, all_rows bigint, kept_rows bigint, emptied_bytes bigint) ON COMMIT DROP;
\pset format unaligned
\t on
\o :work/estimate_lines.sql
SELECT format('INSERT INTO estimate SELECT %L, count(*), count(*) FILTER (WHERE %s), %s FROM %s;',
              c.s||'.'||c.t, pg_temp.keep_where(c.s, c.t),
              coalesce((SELECT string_agg(format('coalesce(sum(pg_column_size(x.%I)) FILTER (WHERE %s), 0)', o.col,
                          CASE WHEN (SELECT joins FROM special sp WHERE sp.s = c.s AND sp.t = c.t) IS NULL THEN 'true'
                               ELSE 'p.id IS NOT NULL' END), ' + ')
                        FROM override o WHERE o.s = c.s AND o.t = c.t AND o.emptied), '0'),
              pg_temp.from_sql(c.s, c.t))
FROM copy_tab c ORDER BY c.s, c.t;
\o
\t off
\pset format aligned
\i :work/estimate_lines.sql
SELECT e.tab, e.all_rows, e.kept_rows,
       pg_size_pretty(pg_total_relation_size(e.tab::regclass)) now,
       pg_size_pretty(greatest(0, (pg_total_relation_size(e.tab::regclass) * e.kept_rows::numeric / nullif(e.all_rows, 0))
                               - e.emptied_bytes)::bigint) open_copy_estimate
FROM estimate e ORDER BY pg_total_relation_size(e.tab::regclass) DESC LIMIT 30;
SELECT pg_size_pretty(sum(pg_total_relation_size(e.tab::regclass))::bigint) tables_copied_now,
       pg_size_pretty(sum(greatest(0, pg_total_relation_size(e.tab::regclass) * e.kept_rows::numeric / nullif(e.all_rows, 0)
                                   - e.emptied_bytes))::bigint) open_copy_estimate,
       (SELECT pg_size_pretty(sum(pg_total_relation_size(c.oid))) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname IN ('mofs_qa','mofs_ext') AND c.relkind IN ('r','m')) query_interface_and_extension_now
FROM estimate e;
\else
-- the copy: one \copy line per table, from this snapshot into the empty table of the target
\pset format unaligned
\t on
\o :work/copy_lines.sql
SELECT format(E'\\echo %s\n\\copy (SELECT %s FROM %s WHERE %s) TO PROGRAM ''psql -X -q -w -v ON_ERROR_STOP=1 -d %s -c "COPY %s (%s) FROM STDIN"''',
              c.s||'.'||c.t, pg_temp.select_list(c.oid, c.s, c.t), pg_temp.from_sql(c.s, c.t), pg_temp.keep_where(c.s, c.t),
              current_setting('open.dst'), replace(format('%I.%I', c.s, c.t), '"', '\"'), replace(pg_temp.column_list(c.oid), '"', '\"'))
FROM copy_tab c ORDER BY pg_total_relation_size(c.oid) DESC, c.s, c.t;
\o
\t off
\pset format aligned
\i :work/copy_lines.sql
\endif
COMMIT;
