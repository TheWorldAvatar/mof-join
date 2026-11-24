"""Grant Ontop read access to the available release and query schemas."""

import argparse

from database.client import Database, arguments

SCHEMAS = (
    "mofs",
    "mofs_clean",
    "mofs_source_data",
    "mofs_recovered",
    "mofs_context",
    "mofs_quality",
    "mofs_reported",
    "mofs_release",
    "mofs_qa",
    "mofs_ext",
)


def grants_sql():
    """Refresh existing reader grants without creating a role or changing its password."""
    schemas = ",".join(f"'{schema}'" for schema in SCHEMAS)
    return f"""DO $$ DECLARE s text; BEGIN
      IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='mofs_qa_reader') THEN
        FOREACH s IN ARRAY ARRAY[{schemas}] LOOP
          IF to_regnamespace(s) IS NOT NULL THEN
            EXECUTE format('GRANT USAGE ON SCHEMA %I TO mofs_qa_reader',s);
            EXECUTE format(
              'GRANT SELECT ON ALL TABLES IN SCHEMA %I TO mofs_qa_reader',s);
          END IF;
        END LOOP;
      END IF;
    END $$;"""


def main():
    """Repair an existing reader's permissions without rebuilding query tables."""
    parser = argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    db = Database(parser.parse_args())
    if db.execute(
        "SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='mofs_qa_reader')"
    ) != "t":
        raise SystemExit("Reader role is missing; run database.setup_reader first.")
    db.execute("BEGIN;" + grants_sql() + "COMMIT;")
    print("Reader permissions refreshed; credentials and data unchanged.")


if __name__ == "__main__":
    main()
