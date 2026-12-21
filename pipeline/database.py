from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parents[1]

AUDIT_SCHEMA_PATH = (
    PROJECT_ROOT / "sql" / "audit_schema.sql"
)


def initialise_database(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    """Initialise the audit database tables and views."""

    schema_sql = AUDIT_SCHEMA_PATH.read_text(
        encoding="utf-8"
    )

    connection.execute(schema_sql)
