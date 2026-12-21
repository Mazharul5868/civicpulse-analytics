from uuid import UUID

import duckdb

from pipeline.partitions import BatchPartitions
from pipeline.reconciliation import (
    ReconciliationResult,
    reconcile_batch,
)

CORRECTION_CODES: dict[str, str] = {
    "COMP_TYPE": "CATEGORY_ALIAS_MAPPED",
    "ZONE": "ZONE_ALIAS_MAPPED",
    "STATUS": "STATUS_NORMALISED",
}


def persist_row_audit(
    connection: duckdb.DuckDBPyConnection,
    partitions: BatchPartitions,
    *,
    run_id: UUID,
    file_id: str,
    rows_read: int,
    complaint_keys: dict[int, str] | None = None,
) -> ReconciliationResult:
    """Persist sanitised validation outcomes for a processing run."""

    run = connection.execute(
        """
        SELECT
            rl.file_id,
            rl.status,
            parse_filename(rf.storage_ref),
            rl.rows_read,
            rl.rows_loaded,
            rl.rows_set_aside
        FROM run_log AS rl
        INNER JOIN raw_files AS rf
            ON rl.file_id = rf.file_id
        WHERE rl.run_id = ?
        """,
        [run_id],
    ).fetchone()

    if run is None:
        raise ValueError("Processing run does not exist.")

    if run[0] != file_id:
        raise ValueError("Run and source file do not match.")

    if run[1] != "SUCCEEDED":
        raise ValueError(
            "Processing run must be finalised before audit insertion."
        )

    reconciliation = reconcile_batch(
        partitions,
        rows_read=rows_read,
        source_filename=run[2],
    )

    expected_counts = (
        reconciliation.rows_read,
        reconciliation.rows_accepted,
        reconciliation.rows_set_aside,
    )

    if tuple(run[3:6]) != expected_counts:
        raise ValueError(
            "Run log counts do not match reconciled outcomes."
        )

    keys = complaint_keys or {}
    audit_records = []

    for row in partitions.accepted.iter_rows(named=True):

        changed_fields = row["changed_fields"]

        correction_codes = [
            CORRECTION_CODES[field]
            for field in changed_fields
        ]

        if row["scope"] == "BILLING":
            correction_codes.append("BILLING_OUT_OF_SCOPE")

        audit_records.append((
            run_id,
            file_id,
            row["row_number"],
            keys.get(row["row_number"]),
            "LOADED",
            [],
            correction_codes,
            changed_fields,
        ))

    for row in partitions.rejected.iter_rows(named=True):

        audit_records.append((
            run_id,
            file_id,
            row["row_number"],
            keys.get(row["row_number"]),
            "SET_ASIDE",
            row["reason_codes"],
            [],
            [],
        ))

    if audit_records:
        connection.executemany(
            """
            INSERT INTO row_audit (
                run_id,
                file_id,
                row_number,
                complaint_key,
                disposition,
                reason_codes,
                correction_codes,
                changed_fields
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            audit_records,
        )

    return reconciliation