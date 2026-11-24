"""Shared PostgreSQL connection and log-directory command options."""

from pathlib import Path

from support.project import BASE


def connection_options(p):
    """Add explicit connection options and a directory for validation output."""
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--dbname", help="Existing PostgreSQL database name")
    target.add_argument(
        "--service", help="Service name from your PostgreSQL connection configuration"
    )
    p.add_argument("--host")
    p.add_argument("--port")
    p.add_argument("--username")
    p.add_argument("--psql", default="psql", help="psql executable or full path")
    p.add_argument(
        "--output-dir",
        "--reports",
        dest="reports",
        type=Path,
        default=BASE / "output/latest_run",
        help="Directory for generated logs and validation results",
    )
