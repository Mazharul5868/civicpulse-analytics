from datetime import date

import duckdb
import pytest
from pipeline.database import initialise_database
from pipeline.run_tracking import (
    finish_run,
    register_source_file,
    start_run,
)


@pytest.fixture
def connection():
    """Create an isolated audit database."""

    con = duckdb.connect(":memory:")
    initialise_database(con)

    try:
        yield con
    finally:
        con.close()


@pytest.fixture
def source_file(tmp_path):
    """Create a synthetic source file."""

    file_path = tmp_path / "complaints_2026_03.csv"

    file_path.write_text(
        "COMP_NO,COMP_TYPE\nKJ100001,LEAKAGE\n",
        encoding="utf-8",
    )

    return file_path


@pytest.fixture
def file_id(connection, source_file):
    """Register the synthetic source file."""

    return register_source_file(
        connection,
        source_file,
        file_kind="complaints",
        source_month=date(2026, 3, 1),
        raw_root=source_file.parent,
    )


def test_source_file_registration(
    connection,
    source_file,
    file_id,
):
    """Repeated registration must preserve a single file entry."""

    repeated_file_id = register_source_file(
        connection,
        source_file,
        file_kind="complaints",
        source_month=date(2026, 3, 1),
        raw_root=source_file.parent,
    )

    records = connection.execute(
        """
        SELECT file_id, storage_ref
        FROM raw_files
        """
    ).fetchall()

    assert repeated_file_id == file_id
    assert records == [(file_id, source_file.name)]


def test_successful_run(connection, file_id):
    """Record a successful run with reconciled row counts."""

    run_id = start_run(
        connection,
        file_id=file_id,
        rules_version="test-rules",
        code_version="test-commit",
    )

    finish_run(
        connection,
        run_id=run_id,
        status="SUCCEEDED",
        rows_read=4,
        rows_loaded=3,
        rows_set_aside=1,
    )

    result = connection.execute(
        """
        SELECT
            status,
            rows_read,
            rows_loaded,
            rows_set_aside
        FROM run_log
        WHERE run_id = ?
        """,
        [run_id],
    ).fetchone()

    assert result == ("SUCCEEDED", 4, 3, 1)


def test_failed_run(connection, file_id):
    """Record a failed run with its error code."""

    run_id = start_run(
        connection,
        file_id=file_id,
        rules_version="test-rules",
        code_version="test-commit",
    )

    finish_run(
        connection,
        run_id=run_id,
        status="FAILED",
        error_code="FILE_SCHEMA_UNSUPPORTED",
    )

    result = connection.execute(
        """
        SELECT status, error_code
        FROM run_log
        WHERE run_id = ?
        """,
        [run_id],
    ).fetchone()

    assert result == (
        "FAILED",
        "FILE_SCHEMA_UNSUPPORTED",
    )