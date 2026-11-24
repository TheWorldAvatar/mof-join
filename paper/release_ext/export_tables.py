#!/usr/bin/env python3
"""Export the 13 tables that the figure scripts read, from the joined database.

The figure scripts in figures/ read 13 tables by file and column name, in the shape of an earlier set of tables
(results/inputs_2026-10-27, called "27 Oct" below and in the report). This script writes the same 13 files, with the
columns those scripts read, filled from the joined database
(database mofs_frameworks, with the query interface mofs_qa that knowledge_graph/database/install.py builds) instead:
one row per release entry of the matching source (NIST: one row per isotherm, with linked = the release links it to a
framework; Park: one per procedure).

Where each column comes from (first one that has a value wins; export_report.md counts how each was filled):
  keys and names        the entry key and display name of the release (the key columns of the earlier tables match them)
  refcodes              the provider's refcode claim (mofs.chemistry_assertions, csd_refcode)
  numbers               the release observations (mofs_context.observations, what the query layer reads); for each
                        source and property the provider's own method (the one with most entries), so the
                        Zeo++ refinements of the database on a few structures never replace provider values; units converted back
                        where the earlier table used another unit (K -> degrees C)
  CSD pore values       the stored CCDC values (mofs_qa.geometry, source csd)
  ARC-MOF CO2 uptake    benchmark scenario arc_CO2_N2_post_comb_vsa_adsorption, moved from the "_repeat" entries
                        to their parent entry (mofs_qa.arc_uptake_membership)
  flags and labels      the release's own fields where it has them (framework_labels, the Bio-MOF labels in
                        mofs_reported.bio_labels, topology_assertions), else the provider's raw row (mofs.records)
  experimental flags    ARC-MOF: the provider's rule, entry name DB12- or DB14- (on release 20261029 it agreed with the
                        release's own flag on 834,927 of 834,928 entries; the Framework release has no entry-level flag);
                        QMOF: the provider's raw field info.synthesized
  CoRE 2025 refcodes    the release gives CoRE 2025 entries no refcode claim, so they are read from the
                        CoRE import audit table or the provider's raw row
  ARC-MOF node and      carried over from the earlier table by entry name (the provider's MOFid output; --oct27)
  linker SMILES        , and counted as such in the report. The Framework release holds its own MOFid runs
                        per framework (mofs_recovered.fragment_runs), not per ARC-MOF entry; switching to them is a
                        separate choice

Rows: CSD = every CSD entry of the release (the full CSD MOF Subset); ARC-MOF = entries of the provider's
collection, "_repeat" copies left out; MOFSimplify = entries with a thermal-stability value (the earlier table was the
thermal set); MOFX-DB = entries whose raw 'database' field says ToBaCCo (all MOFX-DB entries if none does; the
report says which).

Reads only; creates nothing in the database (temporary tables only). Writes
  results/inputs_release_20261118/<the 13 file names>   per-structure tables; they hold CSD rows, so they stay on this machine
  results/inputs_release_20261118/export_report.md      counts only (rows, filled values, how filled): safe to share

Run (about 10 to 20 minutes, most of it one pass over the observations):
    cd paper
    PGPORT=5433 PGDATABASE=mofs_frameworks python3 release_ext/export_tables.py
"""
import argparse
import csv
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
os.environ.setdefault("PGPORT", "5433")
os.environ.setdefault("PGHOST", "/var/run/postgresql")
os.environ.setdefault("PGDATABASE", "mofs_frameworks")

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--out", type=Path, default=REPO / "results" / "inputs_release_20261118")
ap.add_argument("--label", default="the Framework release 20261117-framework-v1", help="the release's name in the report")
ap.add_argument("--oct27", type=Path, default=REPO / "results" / "inputs_2026-10-27", help="the earlier tables: two ARC-MOF SMILES columns and the comparison in the report")
args = ap.parse_args()
OUT = args.out.resolve()
REP = OUT / "_report"           # aggregate tables behind export_report.md
OUT.mkdir(parents=True, exist_ok=True)
REP.mkdir(parents=True, exist_ok=True)
csv.field_size_limit(sys.maxsize)


def lit(s):
    return "'" + str(s).replace("'", "''") + "'"


def ident(s):
    return '"' + s.replace('"', '""') + '"'


# ------------------------------------------------------------------------------------------- what to write
# getter kinds (each yields entity_id, value, how):
#   key | name | ref | keyref                         entry key, display name, refcode claim, key when refcode-shaped
#   obs property unit [offset] [fmt] [prefer]        release observation, provider method (prefer = ILIKE pattern)
#   csdgeom column                                   stored CCDC pore value by refcode
#   raw key | rawbool key | rawref key               provider raw row (rawref: leading refcode of the text)
#   label pattern | biolabel                         mofs.framework_labels property ILIKE / mofs_reported.bio_labels by refcode
#   topo pattern                                     mofs_clean.topology_assertions, source_field ILIKE (not the -zeo one)
#   namerule                                         ARC-MOF entry name starts DB12- or DB14- (the provider's experimental rule)
#   c25audit | subset | arcup                        CoRE 2025 import audit refcode, CoRE 2019 ASR/FSR file, ARC uptake
#   chem namespace                                   mofs.chemistry_assertions value of that namespace
#   oct27 file keycol valcol                         carried over from the earlier table (only where the release has nothing)
PLD, LCD, LFPD, A = "pore_limiting_diameter", "largest_cavity_diameter", "free_path_cavity_diameter", "angstrom"
TABLES = [
    dict(t="csd", file="csd_final2.csv", source="csd", cols=[
        ("CSD refcode", [("key",)]),
        ("pore_limiting_diameter", [("csdgeom", "pld")]),
        ("max_pore_diameter", [("csdgeom", "ccdc_max_pore_diameter")]),
    ]),
    dict(t="core2019", file="core2019final2.csv", source="core2019", cols=[
        ("filename_x", [("key",)]),
        ("csd_refcode", [("ref",)]),
        ("PLD", [("obs", PLD, A)]),
        ("LCD", [("obs", LCD, A)]),
        ("LFPD", [("obs", LFPD, A)]),
        ("ASA_m2_g", [("obs", "accessible_surface_area_gravimetric", "m^2/g")]),
        ("cm3_g", [("obs", "crystal_density", "g/cm^3")]),
        ("ASR_FSR", [("subset",)]),
    ]),
    dict(t="core2025", file="CR_CoRE_MOF_2025_merged_output2.csv", source="core2025", cols=[
        ("coreid", [("key",)]),
        ("name", [("name",)]),
        ("csd_refcode", [("ref",), ("c25audit",), ("rawref", "csd_refcode"), ("rawref", "refcode")]),
        ("PLD (Å)", [("obs", PLD, A)]),
        ("LCD (Å)", [("obs", LCD, A)]),
        ("LFPD (Å)", [("obs", LFPD, A)]),
        ("ASA (m2/g)", [("obs", "accessible_surface_area_gravimetric", "m^2/g")]),
        ("Density (g/cm3)", [("obs", "crystal_density", "g/cm^3")]),
        ("Thermal_stability", [("obs", "thermal_stability_prediction", "K", -273.15)]),
        ("Solvent_stability", [("obs", "solvent_stability_prediction", "class_or_probability")]),
        ("Water_stability", [("obs", "water_stability_probability_prediction", "1")]),
        ("topology(AllNodes)", [("topo", "%allnodes%"), ("raw", "topology(AllNodes)")]),
        ("Extension", [("raw", "Extension")]),                                                  # Fig. 5 (realised_hyp.py)
    ]),
    dict(t="qmof", file="qmoffinal.csv", source="qmof", cols=[
        ("qmof_id", [("key",)]),
        ("name", [("name",)]),
        ("csdrefcode", [("ref",)]),
        ("info.synthesized", [("rawbool", "info.synthesized")]),
        ("info.pld", [("obs", PLD, A)]),
        ("info.lcd", [("obs", LCD, A)]),
        ("info.density", [("obs", "crystal_density", "g/cm^3")]),
        ("outputs.pbe.bandgap", [("obs", "bandgap", "eV", None, None, "%pbe%")]),
        ("info.mofid.smiles", [("raw", "info.mofid.smiles"), ("chem", "mofid")]),             # Fig. 5 (recommend.py)
    ]),
    dict(t="arc", file="arc_mof_exp_final.csv", source="arc", cols=[
        ("Name", [("key",)]),
        ("Experimental", [("namerule",)]),
        ("Df", [("obs", PLD, A)]),
        ("Di", [("obs", LCD, A)]),
        ("Dif", [("obs", LFPD, A)]),
        ("gASA", [("obs", "surface_area_gravimetric", "m^2/g")]),
        ("post_combustion_vsa_mmol_g_uptake", [("arcup",)]),
        ("smiles_nodes", [("oct27", "arc_mof_exp_final.csv", "Name", "smiles_nodes")]),        # Fig. 5 (recommend.py)
        ("smiles_linkers", [("oct27", "arc_mof_exp_final.csv", "Name", "smiles_linkers")]),
    ]),
    dict(t="mofsimplify", file="full_TSD_data_edited.csv", source="mofsimplify", cols=[
        ("CoRE_name", [("key",)]),
        ("refcode", [("ref",), ("keyref",)]),
        ("doi", [("raw", "doi")]),
        ("assigned_T_decomp (°C)", [("obs", "thermal_stability_observation", "K", -273.15)]),
        ("ANN_predicted_T_decomp (°C)", [("obs", "thermal_stability_prediction", "K", -273.15)]),
        ("Df (Å)", [("obs", PLD, A)]),
        ("Di (Å)", [("obs", LCD, A)]),
        ("Dif (Å)", [("obs", LFPD, A)]),
    ]),
    dict(t="ws24", file="labels_WS24s_edited.csv", source="ws24", cols=[
        ("refcode", [("ref",), ("keyref",)]),
        ("Burtch label", [("obs", "water_stability_ordinal", "ordinal_class", None, "int")]),
        ("DOI", [("raw", "DOI")]),
        ("name in manuscript", [("raw", "name in manuscript")]),
        ("common name", [("raw", "common name (can use CCDC portal, if there is a Synonyms entry)"), ("raw", "common name"), ("name",)]),
    ]),
    dict(t="synmof", file="SynMOF_A_cleaned_output.csv", source="synmof", cols=[
        ("filename", [("key",)]),
        ("csd_refcode", [("ref",)]),
        ("temperature_Celsius", [("obs", "synthesis_temperature", "K", -273.15)]),
        ("time_h", [("obs", "synthesis_duration", "h")]),
        ("Yield_Percent", [("obs", "synthesis_yield", "%")]),
    ]),
    dict(t="bio", file="bio_final.csv", source="bio", cols=[
        ("Refcode", [("key",)]),
        ("pore_limiting_diameter", [("obs", PLD, A)]),
        ("largest_cavity_diameter", [("obs", LCD, A)]),
        ("largest_included_sphere_along_free_sphere_path", [("obs", LFPD, A)]),
        ("Biocompatibility", [("label", "%biocompat%"), ("biolabel",), ("raw", "Biocompatibility")]),
    ]),
    dict(t="mofxdb", file="tobacco_final3.csv", source="mofxdb", cols=[
        ("id", [("key",)]),
        ("name", [("name",)]),
        ("database", [("raw", "database")]),   # the raw field holds the sub-database (ToBaCCo, ...)
        ("pld", [("obs", PLD, A)]),
        ("lcd", [("obs", LCD, A)]),
        ("void_fraction", [("obs", "void_fraction", "1")]),
        ("surface_area_m2g", [("obs", "surface_area_gravimetric", "m^2/g")]),
    ]),
    dict(t="boyd", file="tobassco_final.csv", source="boyd", cols=[
        ("MOFname", [("key",)]),
        ("CO2_binary_uptake_P0.15bar_T298K [mmol/g]", [("raw", "CO2_binary_uptake_P0.15bar_T298K [mmol/g]")]),   # Fig. 5
        ("surface_area [m^2/g]", [("raw", "surface_area [m^2/g]")]),
        ("largest_free_sphere_diameter [A]", [("raw", "largest_free_sphere_diameter [A]")]),
    ]),
]
CUSTOM = {  # tables that are not one row per entry
    "nist": ("nist_exp.csv", ["doi", "material", "gas", "temperature_K"]),
    "park": ("park_mof_final3.csv", ["name", "doi"]),
}
SOURCES = [d["source"] for d in TABLES]
RAW_SOURCES = sorted({d["source"] for d in TABLES for _c, gs in d["cols"] for g in gs if g[0] in ("raw", "rawbool", "rawref", "subset", "c25audit")})
RAW_KEYS = sorted({(d["source"], g[1]) for d in TABLES for _c, gs in d["cols"] for g in gs if g[0] in ("raw", "rawbool", "rawref")})
OBS_NEED = sorted({(d["source"], g[1], g[2]) for d in TABLES for _c, gs in d["cols"] for g in gs if g[0] == "obs"})
PREFER = {(d["source"], g[1], g[2]): g[5] for d in TABLES for _c, gs in d["cols"] for g in gs if g[0] == "obs" and len(g) > 5 and g[5]}
CARRY = sorted({(d["t"],) + tuple(g[1:4]) for d in TABLES for _c, gs in d["cols"] for g in gs if g[0] == "oct27"})
CARRY_FILE = OUT / "_carry" / "oct27_values.csv"   # per-structure values from the earlier tables: stays on this machine like the tables


def write_carry():
    """(t, key, col, value) rows for the columns carried over from the earlier tables."""
    CARRY_FILE.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(CARRY_FILE, "w", newline="", encoding="utf-8") as out:
        w = csv.writer(out)
        w.writerow(["t", "key", "col", "v"])
        for t, f, keycol, valcol in CARRY:
            src = args.oct27 / f
            if not src.exists():
                print(f"carry-over: {src} not found, {valcol} stays empty")
                continue
            with open(src, newline="", encoding="utf-8-sig") as fh:
                for row in csv.DictReader(fh):
                    k, v = (row.get(keycol) or "").strip(), (row.get(valcol) or "").strip()
                    if k and v:
                        w.writerow([t, k, valcol, v]); n += 1
    return n

# ------------------------------------------------------------------------------------------- the SQL script
S = []


def sql(s):
    S.append(s.strip())


def echo(msg):
    S.append(f"\\echo {msg}")


def copy(select, path):
    """One-line \\copy of a SELECT to a CSV file with a header."""
    one = " ".join(select.split())
    S.append(f"\\copy ({one}) TO {lit(str(path))} WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')")


sql("""
\\set ON_ERROR_STOP 1
SET client_encoding = 'UTF8';
SET work_mem = '512MB';
SET statement_timeout = 0;
CREATE FUNCTION pg_temp.refc(t text) RETURNS text LANGUAGE sql IMMUTABLE AS
  $$ SELECT substring(upper(trim(t)) from '^([A-Z]{6}(?:[0-9]{2})?)$') $$;
CREATE FUNCTION pg_temp.refprefix(t text) RETURNS text LANGUAGE sql IMMUTABLE AS
  $$ SELECT substring(trim(t) from '^(?:core_)?([A-Z]{6}(?:[0-9]{2})?)(?:[^0-9A-Za-z]|$)') $$;
CREATE FUNCTION pg_temp.tf(t text) RETURNS text LANGUAGE sql IMMUTABLE AS
  $$ SELECT CASE WHEN lower(trim(t)) IN ('1', 'true', 't', 'yes', 'y', '1.0') THEN 'TRUE'
                 WHEN lower(trim(t)) IN ('0', 'false', 'f', 'no', 'n', '0.0') THEN 'FALSE' END $$;
CREATE FUNCTION pg_temp.rawget(p jsonb, hj jsonb, k text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN jsonb_typeof(p) = 'object' THEN coalesce(
      p ->> k,
      p #>> string_to_array(k, '.'),
      (SELECT e.value FROM jsonb_each_text(p) e WHERE lower(e.key) = lower(k) LIMIT 1))
    WHEN jsonb_typeof(p) = 'array' AND jsonb_typeof(hj) = 'array' THEN
      p ->> (SELECT (x.o - 1)::int FROM jsonb_array_elements_text(hj) WITH ORDINALITY x(v, o) WHERE lower(x.v) = lower(k) LIMIT 1)
  END $$;
""")
echo("1/7 release entries of the 13 sources")
sql(f"""
CREATE TEMP TABLE ent AS
SELECT DISTINCT ON (e.entity_id) e.entity_id, e.source, e.native_key, e.display_name, a.framework_id
FROM mofs.entries e LEFT JOIN mofs.accepted_entries a USING (entity_id)
WHERE e.source IN ({', '.join(lit(s) for s in SOURCES)})
ORDER BY e.entity_id, a.framework_id;
CREATE INDEX ON ent (entity_id); CREATE INDEX ON ent (source, native_key); ANALYZE ent;
CREATE TEMP TABLE rc0 AS
SELECT c.entity_id, upper(trim(c.value)) AS refcode, c.ordinal
FROM mofs.chemistry_assertions c JOIN ent USING (entity_id)
WHERE c.namespace = 'csd_refcode' AND nullif(trim(c.value), '') IS NOT NULL;
CREATE TEMP TABLE rc AS
SELECT DISTINCT ON (r.entity_id) r.entity_id, r.refcode, n.n
FROM rc0 r JOIN (SELECT entity_id, count(DISTINCT refcode) AS n FROM rc0 GROUP BY 1) n USING (entity_id)
ORDER BY r.entity_id, r.ordinal NULLS LAST, r.refcode;
CREATE INDEX ON rc (entity_id);
""")
echo("2/7 observations of the properties the figures read (one pass; the longest step)")
sql("CREATE TEMP TABLE need (source text, property text, unit text);")
sql("INSERT INTO need VALUES " + ", ".join(f"({lit(s)}, {lit(p)}, {lit(u)})" for s, p, u in OBS_NEED) + ";")
sql("""
CREATE TEMP TABLE ob AS
SELECT o.entity_id, e.source, o.property, o.unit, o.method, o.record_id, o.observation_id, o.value
FROM mofs_context.observations o JOIN ent e USING (entity_id)
JOIN need n ON n.source = e.source AND n.property = o.property AND n.unit = o.unit
WHERE o.value IS NOT NULL;
ANALYZE ob;
CREATE TEMP TABLE methods AS
SELECT source, property, unit, method, count(DISTINCT entity_id) AS entries FROM ob GROUP BY 1, 2, 3, 4;
CREATE TEMP TABLE prefer (source text, property text, unit text, pattern text);
""")
if PREFER:
    sql("INSERT INTO prefer VALUES " + ", ".join(f"({lit(s)}, {lit(p)}, {lit(u)}, {lit(v)})" for (s, p, u), v in PREFER.items()) + ";")
sql("""
CREATE TEMP TABLE dom AS
SELECT DISTINCT ON (m.source, m.property, m.unit) m.source, m.property, m.unit, m.method, m.entries
FROM methods m LEFT JOIN prefer f USING (source, property, unit)
ORDER BY m.source, m.property, m.unit, (f.pattern IS NOT NULL AND m.method ILIKE f.pattern) DESC, m.entries DESC, m.method;
CREATE TEMP TABLE val AS
SELECT DISTINCT ON (o.entity_id, o.property, o.unit) o.entity_id, o.source, o.property, o.unit, o.method, o.value
FROM ob o JOIN dom d USING (source, property, unit, method)
ORDER BY o.entity_id, o.property, o.unit, o.record_id NULLS LAST, o.observation_id;
CREATE INDEX ON val (source, property, unit);
CREATE TEMP TABLE several AS
SELECT o.source, o.property, o.unit, count(*) FILTER (WHERE nv > 1) AS entries_with_several_values
FROM (SELECT o.source, o.property, o.unit, o.entity_id, count(DISTINCT o.value) nv
      FROM ob o JOIN dom d USING (source, property, unit, method) GROUP BY 1, 2, 3, 4) o GROUP BY 1, 2, 3;
""")
echo("3/7 raw source rows (flags, labels and keys the release keeps only there)")
sql(f"""
CREATE TEMP TABLE rl AS
SELECT l.record_id, l.entity_id, e.source FROM mofs.record_links l JOIN ent e USING (entity_id)
WHERE e.source IN ({', '.join(lit(s) for s in RAW_SOURCES) or "''"});
CREATE INDEX ON rl (record_id); ANALYZE rl;
CREATE TEMP TABLE rawkeys (source text, key text);
""")
if RAW_KEYS:
    sql("INSERT INTO rawkeys VALUES " + ", ".join(f"({lit(s)}, {lit(k)})" for s, k in RAW_KEYS) + ";")
sql("""
CREATE TEMP TABLE rawrec AS
SELECT rl.entity_id, rl.source, r.id AS record_id, r.table_id, t.locator
FROM rl JOIN mofs.records r ON r.id = rl.record_id JOIN mofs.source_tables t ON t.id = r.table_id;
CREATE INDEX ON rawrec (record_id);
-- a raw row is parsed only when its text (or its table's header) holds the field name, so large rows without it
-- (for example isotherm rows) are never parsed
CREATE TEMP TABLE rawval AS
SELECT x.entity_id, x.source, k.key,
       nullif(trim(pg_temp.rawget(r.payload_json::jsonb, t.headers_json::jsonb, k.key)), '') AS v
FROM rawrec x
JOIN rawkeys k ON k.source = x.source
JOIN mofs.source_tables t ON t.id = x.table_id
JOIN mofs.records r ON r.id = x.record_id
WHERE strpos(lower(r.payload_json), lower(regexp_replace(k.key, '^.*[.]', ''))) > 0
   OR strpos(lower(coalesce(t.headers_json, '')), lower(k.key)) > 0;
CREATE INDEX ON rawval (source, key);
""")

# getters -> cells
sql("CREATE TEMP TABLE carry (t text, key text, col text, v text);")
if CARRY:
    S.append(f"\\copy carry FROM {lit(str(CARRY_FILE))} WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')")
sql("CREATE INDEX ON carry (t, key, col); ANALYZE carry;")
sql("CREATE TEMP TABLE cell (t text, entity_id text, col text, prio int, v text, how text);")


def getter_sql(src, g):
    """SELECT entity_id, v, how for one getter of one source."""
    k = g[0]
    E = f"(SELECT * FROM ent WHERE source = {lit(src)})"
    if k == "key":
        return f"SELECT entity_id, native_key, 'entry key' FROM {E} e"
    if k == "name":
        return f"SELECT entity_id, display_name, 'entry display name' FROM {E} e"
    if k == "ref":
        return f"SELECT e.entity_id, rc.refcode, 'refcode claim (chemistry_assertions)' FROM {E} e JOIN rc USING (entity_id)"
    if k == "keyref":
        return f"SELECT entity_id, pg_temp.refc(native_key), 'entry key, refcode-shaped' FROM {E} e"
    if k == "obs":
        prop, unit = g[1], g[2]
        off = g[3] if len(g) > 3 and g[3] is not None else None
        fmt = g[4] if len(g) > 4 else None
        v = "value"
        if off is not None:
            v = f"round((value + ({off}))::numeric, 4)"
        if fmt == "int":
            v = f"round({v})::bigint"
        return (f"SELECT entity_id, ({v})::text, 'observation ' || property || ' [' || method || ']'"
                f"{' || ' + lit(f' {off:+g}') if off is not None else ''} "
                f"FROM val WHERE source = {lit(src)} AND property = {lit(prop)} AND unit = {lit(unit)}")
    if k == "csdgeom":
        return (f"SELECT e.entity_id, max(g.{g[1]})::text, 'stored CCDC value (mofs_qa.geometry)' FROM {E} e "
                f"JOIN mofs_qa.geometry g ON g.source = 'csd' AND g.native_key = e.native_key WHERE g.{g[1]} IS NOT NULL GROUP BY e.entity_id")
    if k == "raw":
        return (f"SELECT entity_id, min(v), 'raw row: ' || {lit(g[1])} FROM rawval WHERE source = {lit(src)} AND key = {lit(g[1])} "
                f"AND v IS NOT NULL GROUP BY entity_id")
    if k == "rawbool":
        return (f"SELECT entity_id, min(pg_temp.tf(v)), 'raw row: ' || {lit(g[1])} FROM rawval WHERE source = {lit(src)} AND key = {lit(g[1])} "
                f"AND pg_temp.tf(v) IS NOT NULL GROUP BY entity_id")
    if k == "rawref":
        return (f"SELECT entity_id, min(pg_temp.refprefix(v)), 'raw row: leading refcode of ' || {lit(g[1])} FROM rawval "
                f"WHERE source = {lit(src)} AND key = {lit(g[1])} AND pg_temp.refprefix(v) IS NOT NULL GROUP BY entity_id")
    if k == "label":
        return (f"SELECT e.entity_id, min(nullif(trim(l.value), '')), 'framework_labels: ' || min(l.property) FROM {E} e "
                f"JOIN mofs.framework_labels l USING (entity_id) WHERE l.property ILIKE {lit(g[1])} AND nullif(trim(l.value), '') IS NOT NULL GROUP BY e.entity_id")
    if k == "biolabel":   # the Bio-MOF table is keyed by refcode, and so are its entries
        return (f"SELECT e.entity_id, min(nullif(trim(b.label), '')), 'mofs_reported.bio_labels' FROM {E} e "
                f"JOIN mofs_reported.bio_labels b ON upper(trim(b.refcode)) = upper(trim(e.native_key)) "
                f"WHERE nullif(trim(b.label), '') IS NOT NULL GROUP BY e.entity_id")
    if k == "topo":
        return (f"SELECT e.entity_id, min(t.topology), 'topology_assertions: ' || min(t.source_field) FROM {E} e "
                f"JOIN mofs_clean.topology_assertions t USING (entity_id) WHERE t.source = {lit(src)} AND t.source_field ILIKE {lit(g[1])} "
                f"AND t.source_field NOT ILIKE '%zeo%' AND t.is_answerable GROUP BY e.entity_id")
    if k == "chem":
        return (f"SELECT e.entity_id, min(nullif(trim(c.value), '')), 'chemistry_assertions: ' || {lit(g[1])} FROM {E} e "
                f"JOIN mofs.chemistry_assertions c USING (entity_id) WHERE c.namespace = {lit(g[1])} AND nullif(trim(c.value), '') IS NOT NULL GROUP BY e.entity_id")
    if k == "oct27":   # carry rows are keyed by table name, which is the source name for every table here
        return (f"SELECT e.entity_id, min(c.v), '27 Oct table (not in the release)' FROM {E} e JOIN carry c "
                f"ON c.t = {lit(src)} AND c.key = e.native_key AND c.col = {lit(g[3])} GROUP BY e.entity_id")
    if k == "namerule":
        return (f"SELECT entity_id, CASE WHEN native_key ~ '^DB1[24]-' THEN 'TRUE' ELSE 'FALSE' END, 'entry key starts DB12- or DB14-' FROM {E} e")
    if k == "c25audit":
        return (f"SELECT entity_id, min(rf), 'core2025_import_audit.refcode' FROM ("
                f"SELECT e.entity_id, pg_temp.refprefix(c.refcode) AS rf FROM {E} e JOIN mofs.core2025_import_audit c ON c.source_key = e.native_key "
                f"UNION ALL SELECT rl.entity_id, pg_temp.refprefix(c.refcode) FROM rl JOIN mofs.core2025_import_audit c ON c.record_id = rl.record_id "
                f"WHERE rl.source = {lit(src)}) z WHERE rf IS NOT NULL GROUP BY entity_id")
    if k == "subset":
        return (f"SELECT entity_id, string_agg(DISTINCT CASE WHEN locator ~* 'ASR' THEN 'ASR' WHEN locator ~* 'FSR' THEN 'FSR' END, ';'), "
                f"'source file name (ASR or FSR)' FROM rawrec WHERE source = {lit(src)} AND locator ~* '(ASR|FSR)' GROUP BY entity_id")
    if k == "arcup":
        return ("SELECT coalesce(m.parent_entity_id, a.entity_id), min(a.value)::text, "
                "'adsorption arc_CO2_N2_post_comb_vsa_adsorption (on the entry or its _repeat copy)' "
                "FROM mofs_qa.adsorption_cache a LEFT JOIN mofs_qa.arc_uptake_membership m ON m.entity_id = a.entity_id "
                "WHERE a.benchmark_scenario = 'arc_CO2_N2_post_comb_vsa_adsorption' AND a.unit = 'mmol/g' GROUP BY 1")
    raise ValueError(k)


echo("4/7 filling the columns")
for d in TABLES:
    for col, gs in d["cols"]:
        for prio, g in enumerate(gs):
            sql(f"INSERT INTO cell SELECT {lit(d['t'])}, q.* FROM (SELECT x.entity_id, {lit(col)}, {prio}, x.v, x.how FROM "
                f"({getter_sql(d['source'], g)}) x(entity_id, v, how) WHERE nullif(trim(x.v), '') IS NOT NULL) q;")
sql("""
CREATE TEMP TABLE pick AS
SELECT DISTINCT ON (t, entity_id, col) t, entity_id, col, v, how FROM cell ORDER BY t, entity_id, col, prio;
CREATE INDEX ON pick (t, entity_id);
""")

echo("5/7 which entries become rows")
sql("""
CREATE TEMP TABLE arcflag AS SELECT entity_id, bool_or(provider_collection_member) AS member FROM mofs_clean.arc_membership GROUP BY 1;
CREATE INDEX ON arcflag (entity_id);
CREATE TEMP TABLE rowset (t text, entity_id text, why text);
""")
for d in TABLES:
    t, s = d["t"], d["source"]
    if t == "arc":
        sql("""INSERT INTO rowset SELECT 'arc', e.entity_id,
  CASE WHEN (SELECT coalesce(bool_or(member), false) FROM arcflag) THEN 'provider collection member, not a _repeat copy' ELSE 'not a _repeat copy (no collection flag found)' END
FROM ent e LEFT JOIN arcflag f USING (entity_id)
WHERE e.source = 'arc' AND e.native_key !~ '_repeat$'
  AND (coalesce(f.member, false) OR NOT (SELECT coalesce(bool_or(member), false) FROM arcflag));""")
    elif t == "mofsimplify":
        sql("""INSERT INTO rowset SELECT 'mofsimplify', e.entity_id, 'has a thermal-stability value' FROM ent e
WHERE e.source = 'mofsimplify' AND EXISTS (SELECT 1 FROM val v WHERE v.entity_id = e.entity_id
  AND v.property IN ('thermal_stability_observation', 'thermal_stability_prediction'));""")
    elif t == "mofxdb":
        sql("""INSERT INTO rowset SELECT 'mofxdb', e.entity_id,
  CASE WHEN (SELECT count(*) FROM pick WHERE t = 'mofxdb' AND col = 'database' AND v ~* 'tobacco') > 0 THEN 'labelled ToBaCCo' ELSE 'all MOFX-DB entries (no ToBaCCo label found)' END
FROM ent e LEFT JOIN pick p ON p.t = 'mofxdb' AND p.entity_id = e.entity_id AND p.col = 'database'
WHERE e.source = 'mofxdb' AND (p.v ~* 'tobacco' OR (SELECT count(*) FROM pick WHERE t = 'mofxdb' AND col = 'database' AND v ~* 'tobacco') = 0);""")
    else:
        sql(f"INSERT INTO rowset SELECT {lit(t)}, entity_id, 'every entry' FROM ent WHERE source = {lit(s)};")
sql("CREATE INDEX ON rowset (t, entity_id); ANALYZE rowset;")

echo("6/7 writing the tables")
for d in TABLES:
    cols = ", ".join(f"max(p.v) FILTER (WHERE p.col = {lit(c)}) AS {ident(c)}" for c, _g in d["cols"])
    copy(f"SELECT {cols} FROM rowset r LEFT JOIN pick p ON p.t = r.t AND p.entity_id = r.entity_id "
         f"WHERE r.t = {lit(d['t'])} GROUP BY r.entity_id ORDER BY r.entity_id", OUT / d["file"])
copy("""SELECT c.doi AS doi,
  coalesce(nullif(trim(c.adsorbent_name), ''), nullif(c.context_json::jsonb #>> '{adsorbent,name}', ''),
           CASE WHEN jsonb_typeof(c.context_json::jsonb -> 'adsorbent') = 'string' THEN c.context_json::jsonb ->> 'adsorbent' END,
           nullif(c.context_json::jsonb ->> 'material', ''), n.label, c.external_id) AS material,
  c.gas AS gas, c.temperature_k AS "temperature_K",
  EXISTS (SELECT 1 FROM mofs_qa.curve_links cl WHERE cl.isotherm_id = c.id) AS linked
FROM mofs_qa.curves c
LEFT JOIN LATERAL (SELECT min(nm.label) AS label FROM mofs_qa.curve_links cl JOIN mofs.names nm ON nm.framework_id = cl.framework_id WHERE cl.isotherm_id = c.id) n ON true
WHERE c.source = 'nist' ORDER BY c.id""", OUT / CUSTOM["nist"][0])
copy("SELECT product_name AS name, doi FROM mofs_qa.procedures WHERE source = 'park' ORDER BY record_id", OUT / CUSTOM["park"][0])

echo("7/7 report tables (counts only)")
copy("SELECT r.t, r.why, count(*) AS n_rows FROM rowset r GROUP BY 1, 2 ORDER BY 1, 2", REP / "rows.csv")
copy("SELECT p.t, p.col, p.how, count(*) AS n_values FROM pick p JOIN rowset r USING (t, entity_id) GROUP BY 1, 2, 3 ORDER BY 1, 2, 4 DESC", REP / "how.csv")
copy("""SELECT m.source, m.property, m.unit, m.method, m.entries, (d.method IS NOT NULL) AS chosen, s.entries_with_several_values
FROM methods m LEFT JOIN dom d USING (source, property, unit, method) LEFT JOIN several s ON s.source = m.source AND s.property = m.property AND s.unit = m.unit AND d.method IS NOT NULL
ORDER BY 1, 2, 3, 5 DESC""", REP / "methods.csv")
copy("""SELECT 'all ARC-MOF entries' AS what, count(*) AS n FROM ent WHERE source = 'arc'
UNION ALL SELECT '_repeat copies', count(*) FROM ent WHERE source = 'arc' AND native_key ~ '_repeat$'
UNION ALL SELECT 'other entries, provider collection member', count(*) FROM ent e JOIN arcflag f USING (entity_id) WHERE e.source = 'arc' AND e.native_key !~ '_repeat$' AND f.member
UNION ALL SELECT 'other entries, not a collection member', count(*) FROM ent e LEFT JOIN arcflag f USING (entity_id) WHERE e.source = 'arc' AND e.native_key !~ '_repeat$' AND NOT coalesce(f.member, false)
UNION ALL SELECT 'MOFSimplify entries (all; rows = those with a thermal value)', count(*) FROM ent WHERE source = 'mofsimplify'
UNION ALL SELECT 'MOFX-DB entries (all)', count(*) FROM ent WHERE source = 'mofxdb'
UNION ALL SELECT 'entries with more than one refcode claim', count(*) FROM rc WHERE n > 1
UNION ALL SELECT 'NIST isotherms', count(*) FROM mofs_qa.curves WHERE source = 'nist'
UNION ALL SELECT 'NIST isotherms with the adsorbent name in their context', count(*) FROM mofs_qa.curves WHERE source = 'nist'
  AND (nullif(context_json::jsonb #>> '{adsorbent,name}', '') IS NOT NULL OR jsonb_typeof(context_json::jsonb -> 'adsorbent') = 'string' OR nullif(context_json::jsonb ->> 'material', '') IS NOT NULL)
UNION ALL SELECT 'Park procedures', count(*) FROM mofs_qa.procedures WHERE source = 'park'
UNION ALL SELECT 'Park procedures marked as a duplicate row', count(*) FROM mofs_reported.park WHERE duplicate_of IS NOT NULL
UNION ALL SELECT 'Bio-MOF label rows (mofs_reported.bio_labels)', count(*) FROM mofs_reported.bio_labels""", REP / "notes.csv")
copy("""SELECT k.source, k.key, count(DISTINCT s.entity_id) FILTER (WHERE s.v IS NOT NULL) AS entries_with_value,
  (SELECT count(DISTINCT entity_id) FROM rawrec x WHERE x.source = k.source) AS entries_with_a_raw_row
FROM rawkeys k LEFT JOIN rawval s ON s.source = k.source AND s.key = k.key GROUP BY 1, 2 ORDER BY 1, 2""", REP / "raw_keys.csv")
copy("""SELECT p.t, p.col, a.how AS first, b.how AS second, count(*) AS entries, count(*) FILTER (WHERE a.v = b.v) AS same_value
FROM pick p JOIN cell a ON a.t = p.t AND a.entity_id = p.entity_id AND a.col = p.col AND a.prio = 0
JOIN cell b ON b.t = p.t AND b.entity_id = p.entity_id AND b.col = p.col AND b.prio = 1
WHERE (p.t, p.col) IN (('bio', 'Biocompatibility'), ('core2025', 'csd_refcode'))
GROUP BY 1, 2, 3, 4 ORDER BY 1, 2""", REP / "agreement.csv")
copy("SELECT v AS label, count(*) AS entries FROM pick WHERE t = 'mofxdb' AND col = 'database' GROUP BY 1 ORDER BY 2 DESC LIMIT 25", REP / "mofxdb_labels.csv")
# field names only (no values): where the release keeps what the earlier tables had, for the Bio-MOF Biocompatibility
# label, the WS24 common name and the Fig. 5 inputs (ARC-MOF SMILES and working capacities, QMOF MOFid, Boyd-Woo CO2,
# CoRE 2025 Extension). Raw tables: their header, or the keys of one row.
sql("""
CREATE TEMP TABLE srctab AS
SELECT DISTINCT ON (l.source_table_id) e.source, l.source_table_id AS table_id, l.record_id
FROM mofs.record_links l JOIN ent e USING (entity_id) ORDER BY l.source_table_id, l.record_id;
""")
copy("""SELECT x.source, f.field, count(*) AS source_tables, sum(t.row_count) AS rows_in_those_tables
FROM srctab x JOIN mofs.source_tables t ON t.id = x.table_id LEFT JOIN mofs.records r ON r.id = x.record_id
CROSS JOIN LATERAL (SELECT CASE WHEN pg_input_is_valid(t.headers_json, 'jsonb') THEN t.headers_json::jsonb END AS h,
                           CASE WHEN pg_input_is_valid(r.payload_json, 'jsonb') THEN r.payload_json::jsonb END AS p) j
CROSS JOIN LATERAL (
  SELECT jsonb_array_elements_text(CASE WHEN jsonb_typeof(j.h) = 'array' THEN j.h ELSE '[]'::jsonb END)
  UNION SELECT jsonb_object_keys(CASE WHEN jsonb_typeof(j.p) = 'object' THEN j.p ELSE '{}'::jsonb END)) f(field)
WHERE f.field !~ '^[A-Z]{6}([0-9]{2})?$' AND length(f.field) < 120
GROUP BY 1, 2 ORDER BY 1, 2""", REP / "raw_fields.csv")
copy("""SELECT e.source, 'chemistry_assertions' AS release_table, c.namespace AS field, count(*) AS n_values
FROM ent e JOIN mofs.chemistry_assertions c USING (entity_id) GROUP BY 1, 2, 3
UNION ALL SELECT e.source, 'framework_labels', l.property, count(*) FROM ent e JOIN mofs.framework_labels l USING (entity_id) GROUP BY 1, 2, 3
UNION ALL SELECT e.source, 'observations', o.property || ' [' || o.unit || ']', count(*)
FROM ent e JOIN mofs_context.observations o USING (entity_id) GROUP BY 1, 2, 3
UNION ALL SELECT e.source, 'adsorption_cache', coalesce(a.benchmark_scenario, '(no scenario)') || ' / ' || coalesce(a.field, '') || ' [' || coalesce(a.unit, '') || ']', count(*)
FROM ent e JOIN mofs_qa.adsorption_cache a USING (entity_id) GROUP BY 1, 2, 3
ORDER BY 1, 2, 3""", REP / "release_fields.csv")
# NIST: how many isotherms name each well-known framework, per name field of the release (counts only)
sql("""
CREATE TEMP TABLE nistname AS
SELECT c.id,
  nullif(trim(c.adsorbent_name), '') AS adsorbent_column,
  nullif(c.context_json::jsonb #>> '{adsorbent,name}', '') AS adsorbent_name,
  CASE WHEN jsonb_typeof(c.context_json::jsonb -> 'adsorbent') = 'string' THEN c.context_json::jsonb ->> 'adsorbent' END AS adsorbent_text,
  nullif(c.context_json::jsonb ->> 'material', '') AS material,
  (SELECT string_agg(DISTINCT nm.label, ' | ') FROM mofs_qa.curve_links cl JOIN mofs.names nm ON nm.framework_id = cl.framework_id WHERE cl.isotherm_id = c.id) AS linked_names
FROM mofs_qa.curves c WHERE c.source = 'nist';
""")
copy("""SELECT f.framework,
  count(*) FILTER (WHERE n.adsorbent_column ~* f.rx) AS "adsorbent_name (curve column)",
  count(*) FILTER (WHERE n.adsorbent_name ~* f.rx) AS "adsorbent.name",
  count(*) FILTER (WHERE n.adsorbent_text ~* f.rx) AS "adsorbent (text)",
  count(*) FILTER (WHERE n.material ~* f.rx) AS material,
  count(*) FILTER (WHERE n.linked_names ~* f.rx) AS "linked MOF names",
  count(*) FILTER (WHERE concat_ws(' | ', n.adsorbent_column, n.adsorbent_name, n.adsorbent_text, n.material, n.linked_names) ~* f.rx) AS "any field",
  count(*) FILTER (WHERE concat_ws(' | ', n.adsorbent_column, n.adsorbent_name, n.adsorbent_text, n.material, n.linked_names) ILIKE f.loose) AS "any field, name as part of a longer name"
FROM nistname n CROSS JOIN (VALUES
  ('HKUST-1', '(^|[^A-Za-z0-9-])(HKUST-1|CuBTC|Cu-BTC|Cu3[(]BTC[)]2)([^A-Za-z0-9-]|$)', '%hkust-1%'),
  ('MOF-5', '(^|[^A-Za-z0-9-])(MOF-5|IRMOF-1)([^A-Za-z0-9-]|$)', '%mof-5%'),
  ('UiO-66', '(^|[^A-Za-z0-9-])(UiO-66)([^A-Za-z0-9-]|$)', '%uio-66%'),
  ('(all NIST isotherms)', '.', '%')) f(framework, rx, loose)
GROUP BY 1 ORDER BY 1""", REP / "nist_names.csv")
sql("""
CREATE TEMP TABLE moffam AS SELECT DISTINCT e.framework_id, left(rc.refcode, 6) AS fam FROM ent e JOIN rc USING (entity_id) WHERE e.framework_id IS NOT NULL;
CREATE INDEX ON moffam (framework_id);
""")
copy("""SELECT '(all NIST isotherms with a link)' AS framework, cl.route, count(DISTINCT cl.isotherm_id) AS isotherms
FROM mofs_qa.curve_links cl JOIN mofs_qa.curves c ON c.id = cl.isotherm_id AND c.source = 'nist' GROUP BY 1, 2
UNION ALL SELECT f.framework, cl.route, count(DISTINCT cl.isotherm_id)
FROM mofs_qa.curve_links cl JOIN mofs_qa.curves c ON c.id = cl.isotherm_id AND c.source = 'nist'
JOIN moffam m ON m.framework_id = cl.framework_id
JOIN (VALUES ('HKUST-1', 'FIQCEN'), ('MOF-5', 'SAHYIK'), ('UiO-66', 'RUBTAK')) f(framework, fam) ON f.fam = m.fam GROUP BY 1, 2
ORDER BY 1, 2""", REP / "nist_links.csv")
copy("""SELECT k.field, count(*) AS isotherms FROM mofs_qa.curves c
CROSS JOIN LATERAL (SELECT CASE WHEN pg_input_is_valid(c.context_json, 'jsonb') THEN c.context_json::jsonb END AS j) x
CROSS JOIN LATERAL (
  SELECT jsonb_object_keys(CASE WHEN jsonb_typeof(x.j) = 'object' THEN x.j ELSE '{}'::jsonb END)
  UNION SELECT 'adsorbent.' || jsonb_object_keys(CASE WHEN jsonb_typeof(x.j -> 'adsorbent') = 'object' THEN x.j -> 'adsorbent' ELSE '{}'::jsonb END)) k(field)
WHERE c.source = 'nist' GROUP BY 1 ORDER BY 1""", REP / "nist_fields.csv")
echo("done")

# ------------------------------------------------------------------------------------------- run
for need in ("mofs.entries", "mofs.framework_labels", "mofs_reported.bio_labels", "mofs_reported.park", "mofs_qa.geometry",
             "mofs_qa.adsorption_cache", "mofs_qa.arc_uptake_membership", "mofs_qa.curves", "mofs_qa.curve_links", "mofs_qa.procedures"):
    p = subprocess.run(["psql", "-X", "-w", "-Atqc", f"SELECT to_regclass('{need}') IS NOT NULL"], text=True, capture_output=True)
    if p.returncode or p.stdout.strip() != "t":
        sys.exit(f"{need} not found (is the Framework release restored and knowledge_graph/database/install.py run?). {p.stderr.strip()}")
if CARRY:
    print(f"carry-over from the 27 Oct tables: {write_carry():,} values")
script = "\n".join(S) + "\n"
(REP / "export.sql").write_text(script)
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
if proc.wait():
    (REP / "export.log").write_text("\n".join(log) + "\n")
    sys.exit(f"psql failed (see {REP / 'export.log'}; the SQL is in {REP / 'export.sql'})")


# ------------------------------------------------------------------------------------------- report
def read_csv(p):
    with open(p, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def fill_counts(p, cols):
    """rows and non-empty values per column of a CSV file (counts only)."""
    if not p.exists():
        return None, {}
    with open(p, newline="", encoding="utf-8-sig") as fh:
        r = csv.reader(fh)
        hdr = next(r, [])
        idx = {c: hdr.index(c) for c in cols if c in hdr}
        n, f = 0, {c: 0 for c in idx}
        for row in r:
            n += 1
            for c, i in idx.items():
                if i < len(row) and row[i].strip() not in ("", "nan", "NaN", "None"):
                    f[c] += 1
    return n, f


def md_table(rows, cols):
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join(str(r.get(c, "")).replace("|", "/") for c in cols) + " |")
    return out + [""]


def num(x):
    return f"{x:,}" if isinstance(x, int) else ("" if x is None else str(x))


how = read_csv(REP / "how.csv")
L = [f"# The 13 tables rebuilt from {args.label}", "",
     f"Written {time.strftime('%Y-%m-%d %H:%M')} by release_ext/export_tables.py from {os.environ['PGDATABASE']} (port {os.environ['PGPORT']}). "
     f"Counts only. The tables themselves are in {OUT.relative_to(REPO) if OUT.is_relative_to(REPO) else OUT} and stay on this machine.", "",
     "## Rows and filled values, release against 27 Oct", "",
     "Filled = rows with a value in that column. 'How' lists where the release values came from (first source that had one).", ""]
rows_out = []
for d in TABLES + [dict(t=k, file=v[0], cols=[(c, None) for c in v[1]]) for k, v in CUSTOM.items()]:
    cols = [c for c, _g in d["cols"]]
    nr, fr = fill_counts(OUT / d["file"], cols)
    no, fo = fill_counts(args.oct27 / d["file"], cols)
    for i, c in enumerate(cols):
        hw = "; ".join(f"{h['how']}: {int(h['n_values']):,}" for h in how if h["t"] == d["t"] and h["col"] == c)
        rows_out.append({"table": d["file"] if i == 0 else "", "rows 27 Oct": num(no) if i == 0 else "",
                         "rows release": num(nr) if i == 0 else "", "column": c,
                         "filled 27 Oct": num(fo.get(c)) if no is not None else "(file not found)",
                         "filled release": num(fr.get(c)), "how (release)": hw})
L += md_table(rows_out, ["table", "rows 27 Oct", "rows release", "column", "filled 27 Oct", "filled release", "how (release)"])
L += ["## Which entries became rows", ""] + md_table(read_csv(REP / "rows.csv"), ["t", "why", "n_rows"])
L += md_table(read_csv(REP / "notes.csv"), ["what", "n"])
L += ["## Methods: the provider's own method is used (most entries); the others are listed for reference", ""]
L += md_table(read_csv(REP / "methods.csv"), ["source", "property", "unit", "method", "entries", "chosen", "entries_with_several_values"])
L += ["## Raw source rows: entries whose raw row has each field", ""] + md_table(read_csv(REP / "raw_keys.csv"),
                                                                                ["source", "key", "entries_with_value", "entries_with_a_raw_row"])
L += ["## Where two release fields could fill one column: do they agree?", ""] + md_table(read_csv(REP / "agreement.csv"),
                                                                                       ["t", "col", "first", "second", "entries", "same_value"])
L += ["## MOFX-DB database labels (public; used to keep the ToBaCCo rows)", ""] + md_table(read_csv(REP / "mofxdb_labels.csv"), ["label", "entries"])
L += ["## Field names the release holds, per source (names only, no values)", "",
      "To find where the release keeps the Bio-MOF Biocompatibility label, the WS24 common name and the Fig. 5 inputs. "
      "First the provider's raw tables (header, or the keys of one row), then the release's own tables.", ""]
L += md_table(read_csv(REP / "raw_fields.csv"), ["source", "field", "source_tables", "rows_in_those_tables"])
L += md_table(read_csv(REP / "release_fields.csv"), ["source", "release_table", "field", "n_values"])
L += ["## NIST isotherms naming the well-known frameworks, by name field of the release", "",
      "Isotherm curves (not de-duplicated). Same name rule as Fig. 2: the name on its own, so 'UiO-66(Zr)' counts and "
      "'UiO-66-NH2' does not; the last column counts any name that contains it. The table's material column takes the "
      "first of the curve's adsorbent_name, adsorbent.name, adsorbent (text), material, linked MOF names.", ""]
L += md_table(read_csv(REP / "nist_names.csv"), ["framework", "adsorbent_name (curve column)", "adsorbent.name", "adsorbent (text)", "material", "linked MOF names",
                                                 "any field", "any field, name as part of a longer name"])
L += ["The release's own links from isotherm to framework (mofs_qa.curve_links), by route, and the isotherms linked to a MOF whose "
      "refcode family is the framework's (HKUST-1 FIQCEN, MOF-5 SAHYIK, UiO-66 RUBTAK):", ""]
L += md_table(read_csv(REP / "nist_links.csv"), ["framework", "route", "isotherms"])
L += ["Field names in the NIST isotherm context:", ""] + md_table(read_csv(REP / "nist_fields.csv"), ["field", "isotherms"])
(OUT / "export_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("\n".join(L[:len(rows_out) + 9]))
print(f"\nWrote {len(TABLES) + len(CUSTOM)} tables to {OUT} and the report export_report.md ({time.monotonic() - t0:.0f} s).")
