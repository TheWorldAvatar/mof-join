"""Compare PostgreSQL schemas and every stored row using consistent snapshots."""

import hashlib
import json
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

from support.project import write_json

SCHEMAS = (
    "mofs",
    "mofs_registry",
    "mofs_source_data",
    "mofs_clean",
    "mofs_recovered",
    "mofs_context",
    "mofs_quality",
    "mofs_links",
)
# Creation time records a new installation, not a change to scientific content.
IGNORED_ROWS = {"mofs_clean.build_info": "key <> 'created_at'"}
IGNORED_COLUMNS = {"mofs_recovered.imports": ["installed_at"]}


def quote(identifier):
    """Quote a database identifier obtained from PostgreSQL's catalogue."""
    return '"' + identifier.replace('"', '""') + '"'


class Snapshot:
    """Keep an exported read-only snapshot alive while table checks run."""

    def __init__(self, pg):
        """Open one transaction; fail if PostgreSQL cannot export its snapshot."""
        self.pg = pg
        self.errors = tempfile.TemporaryFile(mode="w+")
        self.process = subprocess.Popen(
            pg.command + ["-Atq"],
            env=pg.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.errors,
            text=True,
        )
        self.process.stdin.write(
            "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n"
            "SELECT pg_export_snapshot();\n"
        )
        self.process.stdin.flush()
        self.value = self.process.stdout.readline().strip()
        if not self.value or any(c not in "0123456789ABCDEF-" for c in self.value):
            self.close()
            raise RuntimeError("Could not export PostgreSQL snapshot")

    def prefix(self):
        """Return SQL importing this transaction's stable database snapshot."""
        return (
            "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY; "
            f"SET TRANSACTION SNAPSHOT '{self.value}'; "
        )

    def rows(self, sql):
        """Read catalogue metadata in the same snapshot as the row fingerprints."""
        result = self.pg.query(
            self.prefix() + "SELECT row_to_json(t)::text FROM (" + sql + ") t;"
            " ROLLBACK;"
        )
        return [json.loads(line) for line in result.splitlines() if line]

    def close(self):
        """Release the snapshot even when a comparison fails."""
        p = self.process
        try:
            if p.poll() is None:
                p.stdin.write("ROLLBACK;\n\\q\n")
                p.stdin.flush()
        except (BrokenPipeError, OSError):
            pass
        finally:
            p.stdin.close()
            p.wait()
            p.stdout.close()
            self.errors.close()


def inventory(snapshot, selected_schemas=SCHEMAS):
    """Describe release columns, constraints, indexes, views and sequences."""
    schemas = ",".join("'" + x + "'" for x in selected_schemas)
    return {
        "columns": snapshot.rows(
            "SELECT table_schema,table_name,column_name,ordinal_position,"
            "data_type,udt_name,is_nullable,column_default,is_identity,"
            "identity_generation,collation_name,character_maximum_length,"
            "numeric_precision,numeric_scale,domain_name "
            "FROM information_schema.columns "
            f"WHERE table_schema IN ({schemas}) "
            "ORDER BY table_schema,table_name,ordinal_position"
        ),
        "tables": snapshot.rows(
            "SELECT schemaname,tablename FROM pg_tables "
            f"WHERE schemaname IN ({schemas}) ORDER BY schemaname,tablename"
        ),
        "materialized_views": snapshot.rows(
            "SELECT schemaname,matviewname,definition,ispopulated FROM pg_matviews "
            f"WHERE schemaname IN ({schemas}) ORDER BY schemaname,matviewname"
        ),
        "partitioning": snapshot.rows(
            "SELECT n.nspname,c.relname,pg_get_partkeydef(c.oid) partition_key "
            "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
            f"WHERE n.nspname IN ({schemas}) AND c.relkind='p' ORDER BY 1,2"
        ),
        "views": snapshot.rows(
            "SELECT schemaname,viewname,definition FROM pg_views "
            f"WHERE schemaname IN ({schemas}) ORDER BY schemaname,viewname"
        ),
        "indexes": snapshot.rows(
            "SELECT schemaname,tablename,indexname,indexdef FROM pg_indexes "
            f"WHERE schemaname IN ({schemas}) ORDER BY schemaname,tablename,indexname"
        ),
        "constraints": snapshot.rows(
            "SELECT n.nspname,c.relname,k.conname, "
            "pg_get_constraintdef(k.oid) definition "
            "FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid "
            "JOIN pg_namespace n ON n.oid=c.relnamespace "
            f"WHERE n.nspname IN ({schemas}) ORDER BY 1,2,3"
        ),
        "functions": snapshot.rows(
            "SELECT n.nspname,p.proname,pg_get_function_identity_arguments(p.oid) "
            "arguments,pg_get_functiondef(p.oid) definition "
            "FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace "
            f"WHERE n.nspname IN ({schemas}) AND p.prokind='f' ORDER BY 1,2,3"
        ),
        "triggers": snapshot.rows(
            "SELECT n.nspname,c.relname,t.tgname,pg_get_triggerdef(t.oid) definition "
            "FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid "
            "JOIN pg_namespace n ON n.oid=c.relnamespace "
            f"WHERE n.nspname IN ({schemas}) AND NOT t.tgisinternal ORDER BY 1,2,3"
        ),
        "sequences": snapshot.rows(
            "SELECT schemaname,sequencename,start_value,min_value,max_value,"
            "increment_by,cycle,cache_size,last_value FROM pg_sequences "
            f"WHERE schemaname IN ({schemas}) ORDER BY 1,2"
        ),
    }


def fingerprint(snapshot, schema, table, revised=False):
    """Hash every row, sort the SHA-256 values, then hash that complete multiset.

    Sorting makes physical row order irrelevant while retaining duplicates.
    PostgreSQL sorts on disk when needed; Python uses bounded memory. No sampled
    rows, approximate counts or unordered checksums are used.
    """
    start = time.monotonic()
    qualified = quote(schema) + "." + quote(table)
    condition = IGNORED_ROWS.get(schema + "." + table)
    where = " WHERE " + condition if condition else ""
    row_value = "row_to_json(t)::text"
    ignored = IGNORED_COLUMNS.get(schema + "." + table)
    if ignored:
        row_value = (
            "(to_jsonb(t)" + "".join(" - '" + c + "'" for c in ignored) + ")::text"
        )
    if schema == "mofs_audit" and table in {"changed_rows", "table_counts"}:
        # QA caches are optional; their migration logs are not release content.
        where = " WHERE relation !~ '^mofs_(qa|ext)[.]'"
    if schema == "mofs_audit" and table == "migration_info":
        row_value = "(to_jsonb(t) - 'completed_at')::text"
    if revised and schema + "." + table == "mofs_reported.sources":
        row_value = (
            "(to_jsonb(t)"
            + "".join(
                " #- '{manifest," + key + "}'"
                for key in (
                    "code_sha256",
                    "elapsed_seconds",
                    "runtime",
                    "event_file_sha256",
                )
            )
            + ")::text"
        )
    if revised and schema + "." + table == "mofs_release.build_info":
        row_value = "(to_jsonb(t) #- '{value,code_sha256}')::text"
    sql = (
        snapshot.prefix()
        + "SET LOCAL extra_float_digits=3; SET LOCAL bytea_output='hex'; "
        + "SET LOCAL timezone='UTC'; SET LOCAL datestyle='ISO, YMD'; "
        + "SET LOCAL work_mem='64MB'; "
        + "COPY (SELECT h FROM (SELECT encode(sha256(convert_to("
        + row_value
        + ",'UTF8')),"
        + f"'hex') h FROM {qualified} t{where}) hashes ORDER BY h COLLATE \"C\") "
        + "TO STDOUT; ROLLBACK;"
    )
    h, size = hashlib.sha256(), 0
    with tempfile.TemporaryFile() as errors:
        with subprocess.Popen(
            snapshot.pg.command + ["-Atq", "-c", sql],
            env=snapshot.pg.env,
            stdout=subprocess.PIPE,
            stderr=errors,
        ) as process:
            for block in iter(lambda: process.stdout.read(4 * 1024**2), b""):
                h.update(block)
                size += len(block)
            if process.wait():
                errors.seek(0)
                raise RuntimeError(errors.read().decode(errors="replace"))
    if size % 65:
        raise ValueError("Unexpected row fingerprint output")
    return dict(
        rows=size // 65,
        sha256=h.hexdigest(),
        seconds=round(time.monotonic() - start, 3),
    )


def compare(target, reference, output, workers=2, revised=False):
    """Compare complete release content; write progress and fail on any difference."""
    if not 1 <= workers <= 4:
        raise ValueError("Use between one and four comparison workers")
    selected_schemas = SCHEMAS + (("mofs_reported", "mofs_release") if revised else ())
    models = [
        pg.query("SELECT to_regclass('mofs.frameworks') IS NOT NULL")
        for pg in (target, reference)
    ]
    if models[0] != models[1]:
        raise ValueError("Compare releases with the same Framework identity model")
    if models[0] == "t":
        selected_schemas += ("mofs_audit",)
    snapshots = []
    report = dict(
        status="running",
        schemas=list(selected_schemas),
        audit_exceptions={
            "migration_info": "completion timestamp",
            "changed_rows/table_counts": "optional mofs_qa and mofs_ext cache logs",
        }
        if models[0] == "t"
        else {},
        tables=[],
        excluded_operational_rows=IGNORED_ROWS,
        excluded_operational_columns=IGNORED_COLUMNS,
        excluded_operational_json_paths={
            "mofs_reported.sources.manifest": [
                "code_sha256",
                "elapsed_seconds",
                "runtime",
                "event_file_sha256",
            ],
            "mofs_release.build_info.value": ["code_sha256"],
        }
        if revised
        else {},
    )
    try:
        snapshots = [Snapshot(target)]
        snapshots.append(Snapshot(reference))
        left, right = (inventory(s, selected_schemas) for s in snapshots)
        report["schema_checks"] = {key: left[key] == right[key] for key in left}
        write_json(output, report)
        if not all(report["schema_checks"].values()):
            report["schema_differences"] = {
                key: {"target": left[key], "reference": right[key]}
                for key, passed in report["schema_checks"].items()
                if not passed
            }
            raise ValueError("Database schema inventories differ")

        def one_table(table):
            schema, name = table["schemaname"], table["tablename"]
            a, b = (fingerprint(s, schema, name, revised=revised) for s in snapshots)
            return dict(
                table=schema + "." + name,
                target=a,
                reference=b,
                passed=(a["rows"], a["sha256"]) == (b["rows"], b["sha256"]),
            )

        with ThreadPoolExecutor(max_workers=workers) as pool:
            for result in pool.map(
                one_table,
                left["tables"]
                + [
                    dict(schemaname=r["schemaname"], tablename=r["matviewname"])
                    for r in left["materialized_views"]
                ],
            ):
                report["tables"].append(result)
                write_json(output, report)
                print(
                    "Compared",
                    result["table"],
                    result["target"]["rows"],
                    "OK" if result["passed"] else "DIFFERENT",
                    flush=True,
                )
        report["passed"] = all(t["passed"] for t in report["tables"])
        report["status"] = "complete" if report["passed"] else "failed"
        write_json(output, report)
        if not report["passed"]:
            raise ValueError("Database contents differ; see comparison.json")
        return report
    except BaseException as error:
        report.update(status="failed", error=str(error))
        write_json(output, report)
        raise
    finally:
        for snapshot in snapshots:
            snapshot.close()
