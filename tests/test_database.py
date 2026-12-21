import duckdb
import pytest
from pipeline.database import initialise_database


@pytest.fixture
def connection():
    """Create an isolated in-memory DuckDB database."""

    connection = duckdb.connect(":memory:")

    try:
        initialise_database(connection)
        yield connection
    finally:
        connection.close()

# Verify the database objects
def test_database_schema_created(connection):
    """Verify that all required audit objects exist."""

    objects = connection.execute(
        """
        SELECT table_name, table_type
        FROM information_schema.tables
        WHERE table_schema = 'main'
        """
    ).fetchall()

    assert ("raw_files", "BASE TABLE") in objects
    assert ("run_log", "BASE TABLE") in objects
    assert ("row_audit", "BASE TABLE") in objects
    assert ("rejects", "VIEW") in objects

# Repeated database initialisation
def test_database_initialisation_is_repeatable(connection):
    """Repeated initialisation should not fail or duplicate tables."""

    initialise_database(connection)

    count = connection.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.tables
        WHERE table_schema = 'main'
          AND table_name IN (
              'raw_files',
              'run_log',
              'row_audit',
              'rejects'
          )
        """
    ).fetchone()[0]

    assert count == 4

# Empty rejects view
def test_empty_rejects_view(connection):
    """A newly initialised database should contain no rejected records."""

    count = connection.execute(
        "SELECT COUNT(*) FROM rejects"
    ).fetchone()[0]

    assert count == 0
