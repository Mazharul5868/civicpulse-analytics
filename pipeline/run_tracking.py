import hashlib
import json
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import UUID, uuid4

import duckdb

RAW_ROOT = (
    Path(__file__).resolve().parents[1] / "data" / "raw"
)

# Calculate the source file hash
def calculate_file_hash(file_path: Path) -> str:
    """Calculate the SHA-256 hash of a source file."""

    with file_path.open("rb") as source_file:
        return hashlib.file_digest(
            source_file,
            "sha256",
        ).hexdigest()

# Register source files
def register_source_file(
    connection: duckdb.DuckDBPyConnection,
    file_path: Path,
    *,
    file_kind: str,
    source_month: date | None = None,
    source_revision: str | None = None,
    raw_root: Path = RAW_ROOT,
) -> str:
    """Register an immutable source file and return its identifier."""

    resolved_path = file_path.resolve(strict=True)

    try:
        storage_ref = resolved_path.relative_to(
            raw_root.resolve()
        ).as_posix()

    except ValueError:
        raise ValueError(
            "Source file must be within restricted raw storage."
        ) from None

    sha256 = calculate_file_hash(resolved_path)

    identity = json.dumps([
        file_kind,
        str(source_month),
        sha256,
    ])

    file_id = hashlib.sha256(
        identity.encode("utf-8")
    ).hexdigest()

    connection.execute(
        """
        INSERT INTO raw_files (
            file_id,
            file_kind,
            source_month,
            sha256,
            storage_ref,
            source_revision
        )
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (file_id) DO NOTHING
        """,
        [
            file_id,
            file_kind,
            source_month,
            sha256,
            storage_ref,
            source_revision,
        ],
    )

    return file_id

# Create a processing run
def start_run(
    connection: duckdb.DuckDBPyConnection,
    *,
    file_id: str,
    rules_version: str,
    code_version: str,
) -> UUID:
    """Create a new processing run."""

    source = connection.execute(
        """
        SELECT
            file_kind,
            source_month,
            sha256,
            storage_ref,
            source_revision
        FROM raw_files
        WHERE file_id = ?
        """,
        [file_id],
    ).fetchone()

    if source is None:
        raise ValueError("Source file is not registered.")

    input_manifest = {
        "file_id": file_id,
        "file_kind": source[0],
        "source_month": source[1],
        "sha256": source[2],
        "storage_ref": source[3],
        "source_revision": source[4],
    }

    run_id = uuid4()

    connection.execute(
        """
        INSERT INTO run_log (
            run_id,
            file_id,
            started_at,
            status,
            input_manifest,
            rules_version,
            code_version
        )
        VALUES (?, ?, ?, 'STARTED', ?, ?, ?)
        """,
        [
            run_id,
            file_id,
            datetime.now(UTC),
            json.dumps(input_manifest, default=str),
            rules_version,
            code_version,
        ],
    )

    return run_id

def finish_run(
    connection: duckdb.DuckDBPyConnection,
    *,
    run_id: UUID,
    status: str,
    rows_read: int = 0,
    rows_loaded: int = 0,
    rows_set_aside: int = 0,
    rows_corrected: int = 0,
    error_code: str | None = None,
) -> None:
    """Finalise a processing run with its execution outcome."""

    if status not in {
        "SUCCEEDED",
        "SKIPPED_IDENTICAL",
        "FAILED",
    }:
        raise ValueError("Invalid final run status.")

    if status == "FAILED" and not error_code:
        raise ValueError("Failed runs require an error code.")

    if status == "SUCCEEDED":
        if rows_read != rows_loaded + rows_set_aside:
            raise ValueError("Run row counts do not reconcile.")

    if status == "SKIPPED_IDENTICAL":
        if any((
            rows_read,
            rows_loaded,
            rows_set_aside,
            rows_corrected,
        )):
            raise ValueError(
                "Skipped runs must have zero processed rows."
            )

    finished_at = datetime.now(UTC)

    result = connection.execute(
        """
        UPDATE run_log
        SET
            finished_at = ?,
            duration_ms = date_diff(
                'millisecond',
                started_at,
                ?
            ),
            rows_read = ?,
            rows_loaded = ?,
            rows_set_aside = ?,
            rows_corrected = ?,
            status = ?,
            error_code = ?
        WHERE run_id = ?
          AND status = 'STARTED'
        RETURNING run_id
        """,
        [
            finished_at,
            finished_at,
            rows_read,
            rows_loaded,
            rows_set_aside,
            rows_corrected,
            status,
            error_code,
            run_id,
        ],
    ).fetchone()

    if result is None:
        raise ValueError(
            "Run does not exist or has already been finalised."
        )