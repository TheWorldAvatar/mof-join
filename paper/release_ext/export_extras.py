#!/usr/bin/env python3
"""The release inputs the figure check still took from elsewhere, in one read of the database.

run everything on the release, and show the sources joined both ways, by CSD refcode family and through
the release's framework id. export_tables.py gives the 13 tables; this gives the rest, from the same database
(PostgreSQL settings from PGHOST, PGPORT and PGDATABASE; database default mofs_frameworks). Reads only (temporary
tables only).

  entry_frameworks.csv   every entry of the nine refcode-linked sources: source, native_key, framework_id and its
                         refcode (the entry's csd_refcode claim, else a refcode-shaped entry key). With it the figures
                         can join the sources through the framework id (release_ext/by_framework.py); the refcode
                         family is the first six letters of the refcode, so the family link needs no data change.
  mofid_entries.csv      every entry of the six structure sources with its MOFid run: the run on the entry's own
                         structure file (fragment_runs.source_sha256 = structure_files.sha256), else the only run of its
                         framework in that source; MOFid status, net text (single-node, then all-node after a comma),
                         catenation, accepted node and linker SMILES (MOFid's own SMILES, sorted, "."-joined).
  nist/nist_isotherms.csv   NIST pure-CO2 isotherms in the shape nist/co2_check.py reads, with the points as the release
                         normalises them (pressure_pa, uptake_mmol_g) where every point has both, else the raw values
                         and units; framework = the framework id(s) curve_links gives, families = their refcode families.
  nist/nist_material_links.csv   the same links per NIST material and refcode family (for co2_check.py section 2).
  export_extras_report.md  counts only.
The per-entry files hold CSD refcodes: they stay on this machine and are never shared. The report is counts only.

Run (after the open-copy build or before it; about 10 to 20 minutes):
    cd paper
    python3 release_ext/export_extras.py
"""
import argparse, csv, os, subprocess, sys, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--out", type=Path, default=REPO / "results/inputs_release_20261118/_extra")
args = ap.parse_args()
os.environ.setdefault("PGDATABASE", "mofs_frameworks")
OUT = args.out if args.out.is_absolute() else REPO / args.out
REP = OUT / "report"
for d in (OUT, OUT / "nist", REP):
    d.mkdir(parents=True, exist_ok=True)

REF_SOURCES = ["csd", "core2019", "core2025", "qmof", "arc", "mofsimplify", "ws24", "synmof", "bio"]
STRUCT_SOURCES = ["arc", "boyd", "core2019", "csd", "mofxdb", "qmof"]
CO2_KEY = "CURLTUGMZLYLDI-UHFFFAOYSA-N"


def lit(s):
    return "'" + str(s).replace("'", "''") + "'"


def inlist(xs):
    return ", ".join(lit(x) for x in xs)


S = []


def sql(s):
    S.append(s.strip())


def echo(msg):
    S.append(f"\\echo {msg}")


def copy(select, path):
    one = " ".join(select.split())
    S.append(f"\\copy ({one}) TO {lit(str(path))} WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')")


sql(f"""
\\set ON_ERROR_STOP 1
SET client_encoding = 'UTF8';
SET work_mem = '512MB';
SET statement_timeout = 0;
CREATE FUNCTION pg_temp.refc(t text) RETURNS text LANGUAGE sql IMMUTABLE AS
  $$ SELECT substring(upper(trim(t)) from '^([A-Z]{{6}}(?:[0-9]{{2}})?)$') $$;
""")
echo("1/4 entries, their frameworks and refcodes")
sql(f"""
CREATE TEMP TABLE ent AS
SELECT DISTINCT ON (e.entity_id) e.entity_id, e.source, e.native_key, a.framework_id
FROM mofs.entries e LEFT JOIN mofs.accepted_entries a USING (entity_id)
WHERE e.source IN ({inlist(sorted(set(REF_SOURCES + STRUCT_SOURCES)))})
ORDER BY e.entity_id, a.framework_id;
CREATE INDEX ON ent (entity_id); CREATE INDEX ON ent (source, native_key); CREATE INDEX ON ent (framework_id, source); ANALYZE ent;
CREATE TEMP TABLE rcall AS
SELECT DISTINCT ON (c.entity_id) c.entity_id, pg_temp.refc(c.value) AS refcode
FROM mofs.chemistry_assertions c
WHERE c.namespace = 'csd_refcode' AND pg_temp.refc(c.value) IS NOT NULL
ORDER BY c.entity_id, c.ordinal NULLS LAST, pg_temp.refc(c.value);
CREATE INDEX ON rcall (entity_id); ANALYZE rcall;
CREATE TEMP TABLE eref AS
SELECT e.entity_id, coalesce(r.refcode, pg_temp.refc(e.native_key)) AS refcode,
       CASE WHEN r.refcode IS NOT NULL THEN 'refcode claim' WHEN pg_temp.refc(e.native_key) IS NOT NULL THEN 'entry key' END AS refcode_from
FROM ent e LEFT JOIN rcall r USING (entity_id);
CREATE INDEX ON eref (entity_id); ANALYZE eref;
-- refcodes of every entry of a framework, for the NIST links (any source)
CREATE TEMP TABLE fwref AS
SELECT DISTINCT a.framework_id, x.refcode
FROM mofs.accepted_entries a
JOIN (SELECT entity_id, refcode FROM rcall
      UNION SELECT entity_id, pg_temp.refc(native_key) FROM mofs.entries WHERE source = 'csd') x USING (entity_id)
WHERE a.framework_id IS NOT NULL AND x.refcode IS NOT NULL;
CREATE INDEX ON fwref (framework_id); ANALYZE fwref;
""")
copy(f"""SELECT e.source, e.native_key, e.framework_id, r.refcode, r.refcode_from
FROM ent e JOIN eref r USING (entity_id)
WHERE e.source IN ({inlist(REF_SOURCES)}) AND NOT (e.source = 'arc' AND e.native_key !~ '^DB1[24]-')
ORDER BY 1, 2""", OUT / "entry_frameworks.csv")

echo("2/4 MOFid runs per entry")
sql(f"""
CREATE TEMP TABLE frag AS
SELECT o.group_id,
       string_agg(DISTINCT o.raw_smiles, '.' ORDER BY o.raw_smiles) FILTER (WHERE o.role = 'node') AS nodes,
       string_agg(DISTINCT o.raw_smiles, '.' ORDER BY o.raw_smiles) FILTER (WHERE o.role = 'linker') AS linkers
FROM mofs_recovered.fragment_outputs o WHERE o.accepted GROUP BY o.group_id;
CREATE INDEX ON frag (group_id); ANALYZE frag;
CREATE TEMP TABLE runfile AS
SELECT DISTINCT ON (f.source, f.native_key) f.source, f.native_key, r.group_id,
       count(*) OVER (PARTITION BY f.source, f.native_key) AS runs
FROM mofs_recovered.fragment_runs r
JOIN mofs.structure_files f ON f.source = r.source AND f.sha256 = r.source_sha256
WHERE r.source IN ({inlist(STRUCT_SOURCES)})
ORDER BY f.source, f.native_key, r.group_id;
CREATE INDEX ON runfile (source, native_key); ANALYZE runfile;
CREATE TEMP TABLE runfw AS
SELECT framework_id, source, min(group_id) AS group_id, count(*) AS runs
FROM mofs_recovered.fragment_runs WHERE framework_id IS NOT NULL GROUP BY 1, 2;
CREATE INDEX ON runfw (framework_id, source); ANALYZE runfw;
CREATE TEMP TABLE pick AS
SELECT e.entity_id, e.source, e.native_key, e.framework_id,
       coalesce(f.group_id, CASE WHEN w.runs = 1 THEN w.group_id END) AS group_id,
       CASE WHEN f.group_id IS NOT NULL THEN 'own structure file'
            WHEN w.runs = 1 THEN 'only run of its framework'
            WHEN w.runs > 1 THEN 'none: framework has several runs, none on this file'
            ELSE 'none' END AS run_from,
       f.runs AS runs_on_file
FROM ent e
LEFT JOIN runfile f ON f.source = e.source AND f.native_key = e.native_key
LEFT JOIN runfw w ON w.framework_id = e.framework_id AND w.source = e.source
WHERE e.source IN ({inlist(STRUCT_SOURCES)}) AND NOT (e.source = 'arc' AND e.native_key ~ '_repeat$');
""")
copy("""SELECT p.source, p.native_key, p.framework_id, r0.refcode, p.run_from, p.group_id, r.mofid_status, r.method_commit,
  r.identifiers_json->>'topology' AS topology, r.identifiers_json->>'cat' AS cat, f.nodes, f.linkers
FROM pick p LEFT JOIN mofs_recovered.fragment_runs r USING (group_id) LEFT JOIN frag f USING (group_id)
LEFT JOIN eref r0 USING (entity_id)
ORDER BY 1, 2""", OUT / "mofid_entries.csv")

echo("3/4 NIST CO2 isotherms and their framework links")
sql(f"""
CREATE TEMP TABLE co2 AS
SELECT c.*, CASE WHEN lower(trim(c.gas)) IN ('co2', 'carbon dioxide') THEN 'gas name'
                 WHEN c.gas ILIKE '%CURLTUGMZLYLDI%' THEN 'gas InChIKey'
                 ELSE 'adsorbates field' END AS co2_from
FROM mofs_qa.curves c
WHERE c.source = 'nist' AND (lower(trim(c.gas)) IN ('co2', 'carbon dioxide') OR c.gas ILIKE '%CURLTUGMZLYLDI%'
   OR (nullif(trim(c.gas), '') IS NULL AND (c.adsorbates_json ILIKE '%CURLTUGMZLYLDI%' OR c.adsorbates_json ILIKE '%carbon dioxide%')));
CREATE INDEX ON co2 (id); ANALYZE co2;
CREATE TEMP TABLE pt AS
SELECT p.isotherm_id, count(*) AS n, count(DISTINCT p.component_index) AS ncomp,
       bool_and(p.pressure_pa IS NOT NULL AND p.uptake_mmol_g IS NOT NULL) AS norm,
       json_agg(json_build_array(p.pressure_pa / 1e5, p.uptake_mmol_g) ORDER BY p.point_index)::text AS pts_norm,
       json_agg(json_build_array(p.pressure_raw, p.uptake_raw) ORDER BY p.point_index)::text AS pts_raw,
       min(p.pressure_pa) / 1e5 AS pmin_n, max(p.pressure_pa) / 1e5 AS pmax_n, max(p.uptake_mmol_g) AS qmax_n,
       min(p.pressure_raw) AS pmin_r, max(p.pressure_raw) AS pmax_r, max(p.uptake_raw) AS qmax_r
FROM mofs_qa.points p JOIN co2 ON co2.id = p.isotherm_id GROUP BY p.isotherm_id;
CREATE TEMP TABLE lk AS
SELECT cl.isotherm_id, string_agg(DISTINCT cl.framework_id::text, ';') AS fws,
       string_agg(DISTINCT left(fr.refcode, 6), ';') AS families
FROM mofs_qa.curve_links cl JOIN co2 ON co2.id = cl.isotherm_id
LEFT JOIN fwref fr ON fr.framework_id = cl.framework_id
GROUP BY cl.isotherm_id;
""")
copy(f"""SELECT coalesce(nullif(c.external_id, ''), c.id::text) AS isotherm_id, c.id AS release_curve_id, c.doi AS paper_doi,
  c.adsorbent_name AS material, 'CO2' AS gas, {lit(CO2_KEY)} AS adsorbate_inchikey, c.temperature_k AS "temperature_K",
  CASE WHEN p.norm THEN 'bar' ELSE c.pressure_unit END AS pressure_units,
  CASE WHEN p.norm THEN 'mmol/g' ELSE c.uptake_unit END AS adsorption_units,
  p.n AS n_points, CASE WHEN p.norm THEN p.pmin_n ELSE p.pmin_r END AS pressure_min,
  CASE WHEN p.norm THEN p.pmax_n ELSE p.pmax_r END AS pressure_max,
  CASE WHEN p.norm THEN p.qmax_n ELSE p.qmax_r END AS adsorption_max, false AS mixture,
  CASE WHEN p.norm THEN p.pts_norm ELSE p.pts_raw END AS points_json,
  coalesce(nullif(trim(c.raw_category), ''), 'not stated') AS nist_category,
  CASE WHEN l.fws IS NULL THEN NULL WHEN l.fws LIKE '%;%' THEN 'frameworks ' || l.fws ELSE 'framework ' || l.fws END AS framework,
  l.families, l.isotherm_id IS NOT NULL AS linked,
  CASE WHEN p.norm THEN 'release normalised' ELSE 'raw' END AS values_from
FROM co2 c JOIN pt p ON p.isotherm_id = c.id AND p.ncomp = 1 LEFT JOIN lk l ON l.isotherm_id = c.id
ORDER BY c.id""", OUT / "nist" / "nist_isotherms.csv")
copy("""SELECT c.adsorbent_name AS material, min(c.doi) AS paper_doi, 'refcode family' AS target_source, fam AS target_id,
  'same_framework' AS relation, 'release curve_links' AS method, '' AS matched_name, '' AS evidence, '' AS uses_csd,
  'high' AS confidence, count(*) AS n_isotherms
FROM co2 c JOIN pt p ON p.isotherm_id = c.id AND p.ncomp = 1 JOIN lk l ON l.isotherm_id = c.id
CROSS JOIN LATERAL unnest(string_to_array(l.families, ';')) fam
GROUP BY 1, 4 ORDER BY 1, 4""", OUT / "nist" / "nist_material_links.csv")

echo("4/4 counts for the report")
copy("""SELECT e.source, count(*) AS entries, count(e.framework_id) AS with_framework, count(r.refcode) AS with_refcode,
  count(*) FILTER (WHERE r.refcode_from = 'refcode claim') AS refcode_from_claim,
  count(*) FILTER (WHERE e.framework_id IS NOT NULL AND r.refcode IS NOT NULL) AS with_both,
  count(DISTINCT e.framework_id) AS frameworks, count(DISTINCT left(r.refcode, 6)) AS families
FROM ent e JOIN eref r USING (entity_id) GROUP BY 1 ORDER BY 1""", REP / "entries.csv")
sql(f"""
CREATE TEMP TABLE fam_fw AS
SELECT DISTINCT left(r.refcode, 6) AS family, e.framework_id
FROM ent e JOIN eref r USING (entity_id)
WHERE e.source IN ({inlist(REF_SOURCES)}) AND r.refcode IS NOT NULL AND e.framework_id IS NOT NULL;
""")
copy("""SELECT 'frameworks per refcode family' AS what, CASE WHEN n = 1 THEN '1' WHEN n = 2 THEN '2' WHEN n <= 5 THEN '3-5' ELSE '6 or more' END AS k, count(*) AS n
FROM (SELECT family, count(*) n FROM fam_fw GROUP BY 1) x GROUP BY 1, 2
UNION ALL
SELECT 'refcode families per framework', CASE WHEN n = 1 THEN '1' WHEN n = 2 THEN '2' WHEN n <= 5 THEN '3-5' ELSE '6 or more' END, count(*)
FROM (SELECT framework_id, count(*) n FROM fam_fw GROUP BY 1) x GROUP BY 1, 2 ORDER BY 1, 2""", REP / "family_framework.csv")
copy("""SELECT source, run_from, count(*) AS entries, count(*) FILTER (WHERE runs_on_file > 1) AS several_runs_on_file
FROM pick GROUP BY 1, 2 ORDER BY 1, 2""", REP / "mofid_routes.csv")
copy("""SELECT p.source, r.mofid_status, count(*) AS entries, count(f.linkers) AS with_linkers,
  count(*) FILTER (WHERE r.identifiers_json->>'topology' LIKE '%,%') AS with_all_node_net
FROM pick p JOIN mofs_recovered.fragment_runs r USING (group_id) LEFT JOIN frag f USING (group_id) GROUP BY 1, 2 ORDER BY 1, 2""",
     REP / "mofid_status.csv")
copy("""SELECT coalesce(nullif(trim(gas), ''), '(empty)') AS gas, count(*) AS isotherms FROM mofs_qa.curves WHERE source = 'nist'
GROUP BY 1 ORDER BY 2 DESC LIMIT 15""", REP / "nist_gases.csv")
copy("""SELECT c.co2_from, count(*) AS curves, count(p.isotherm_id) AS with_points, count(*) FILTER (WHERE p.ncomp = 1) AS single_gas,
  count(*) FILTER (WHERE p.ncomp = 1 AND p.norm) AS normalised, count(l.isotherm_id) FILTER (WHERE p.ncomp = 1) AS linked,
  count(l.families) FILTER (WHERE p.ncomp = 1) AS with_family
FROM co2 c LEFT JOIN pt p ON p.isotherm_id = c.id LEFT JOIN lk l ON l.isotherm_id = c.id GROUP BY 1 ORDER BY 1""", REP / "nist_co2.csv")

for need in ("mofs.entries", "mofs.accepted_entries", "mofs.chemistry_assertions", "mofs.structure_files",
             "mofs_recovered.fragment_runs", "mofs_recovered.fragment_outputs", "mofs_qa.curves", "mofs_qa.curve_links",
             "mofs_qa.points"):
    p = subprocess.run(["psql", "-X", "-w", "-Atqc", f"SELECT to_regclass('{need}') IS NOT NULL"], text=True, capture_output=True)
    if p.returncode or p.stdout.strip() != "t":
        sys.exit(f"{need} not found in {os.environ['PGDATABASE']} (port {os.environ.get('PGPORT', 'default')}). {p.stderr.strip()}")
script = "\n".join(S) + "\n"
(REP / "export_extras.sql").write_text(script)
t0 = time.monotonic()
proc = subprocess.Popen(["psql", "-X", "-w", "-q", "-f", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True)
proc.stdin.write(script)
proc.stdin.close()
log = []
for line in proc.stdout:
    line = line.rstrip("\n")
    log.append(line)
    if line and not line.startswith("COPY "):
        print(f"[{time.monotonic() - t0:6.0f} s] {line}", flush=True)
(REP / "export_extras.log").write_text("\n".join(log) + "\n")
if proc.wait():
    sys.exit(f"psql failed (see {REP / 'export_extras.log'}; the SQL is in {REP / 'export_extras.sql'})")


def table(path, title, note=""):
    rows = list(csv.reader(open(path, newline="", encoding="utf-8")))
    if not rows:
        return []
    fmt = lambda v: f"{int(v):,}" if v.isdigit() else v
    out = [f"## {title}", ""] + ([note, ""] if note else [])
    out += ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
    out += ["| " + " | ".join(fmt(v) for v in r) + " |" for r in rows[1:]]
    return out + [""]


L = [f"# Release extras: counts ({time.strftime('%d %b %Y %H:%M')}, database {os.environ['PGDATABASE']}, port {os.environ.get('PGPORT', 'default')})", "",
     f"Written by release_ext/export_extras.py in {time.monotonic() - t0:.0f} s. Counts only; the per-entry files stay on this machine.", ""]
L += table(REP / "entries.csv", "Entries of the release: framework id and refcode",
           "refcode = the entry's csd_refcode claim, else a refcode-shaped entry key; family = its first six letters.")
L += table(REP / "family_framework.csv", "Refcode families and framework ids (entries of the nine refcode-linked sources)")
L += table(REP / "mofid_routes.csv", "MOFid run per entry", "own structure file = the run on the entry's own file (source checksum).")
L += table(REP / "mofid_status.csv", "MOFid status of the runs used")
L += table(REP / "nist_gases.csv", "NIST isotherms per gas field (top 15)")
L += table(REP / "nist_co2.csv", "NIST CO2 isotherms", "single_gas = one adsorbate in the points; only these are written.")
(OUT / "export_extras_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print(f"done in {time.monotonic() - t0:.0f} s: {OUT}/ (report: {OUT / 'export_extras_report.md'})")
