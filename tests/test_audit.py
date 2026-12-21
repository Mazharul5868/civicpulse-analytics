from datetime import date

import duckdb
import polars as pl
from pipeline.audit import persist_row_audit
from pipeline.batch import process_batch
from pipeline.database import initialise_database
from pipeline.partitions import partition_batch_results
from pipeline.reason_codes import RejectReason
from pipeline.reconciliation import reconcile_batch
from pipeline.run_tracking import (
    finish_run,
    register_source_file,
    start_run,
)

from tests.validation_config import (
    COMPLAINT_CATEGORIES,
    DOMAIN_VALUES,
)


def test_rejected_records_are_persisted(tmp_path):
    """Persist a known failing record and reconcile all source rows."""

    source_filename = "complaints_test.csv"

    source_file = tmp_path / source_filename

    source_file.write_text(
        "COMP_NO,REG_DT,CLOSE_DT,COMP_TYPE,ZONE,STATUS\n"
        "KJ100001,14-03-2026 08:12,,LEAKAGE,ZONE 1,OPEN\n"
        "KJ100002,,,LEAKAGE,ZONE 1,OPEN\n"
        "KJ100003,15-03-2026 09:30,,NO WATER,ZONE 2,OPEN\n",
        encoding="utf-8",
    )

    original_content = source_file.read_bytes()

    dataframe = pl.read_csv(
        source_file,
        infer_schema=False,
    )

    connection = duckdb.connect(":memory:")

    try:
        initialise_database(connection)

        file_id = register_source_file(
            connection,
            source_file,
            file_kind="complaints",
            source_month=date(2026, 3, 1),
            raw_root=tmp_path,
        )

        run_id = start_run(
            connection,
            file_id=file_id,
            rules_version="test-rules",
            code_version="test-commit",
        )

        results = process_batch(
            dataframe,
            source_filename=source_filename,
            domain_values=DOMAIN_VALUES,
            complaint_categories=COMPLAINT_CATEGORIES,
        )

        partitions = partition_batch_results(results)

        reconciliation = reconcile_batch(
            partitions,
            rows_read=dataframe.height,
            source_filename=source_filename,
        )

        connection.execute("BEGIN TRANSACTION")

        try:
            # Finalise the parent run before inserting child audit records.
            finish_run(
                connection,
                run_id=run_id,
                status="SUCCEEDED",
                rows_read=reconciliation.rows_read,
                rows_loaded=reconciliation.rows_accepted,
                rows_set_aside=reconciliation.rows_set_aside,
            )

            persist_row_audit(
                connection,
                partitions,
                run_id=run_id,
                file_id=file_id,
                rows_read=dataframe.height,
            )

            connection.execute("COMMIT")

        except Exception:
            connection.execute("ROLLBACK")
            raise

        rejected_records = connection.execute(
            """
            SELECT
                source_filename,
                row_number,
                reason_codes
            FROM rejects
            WHERE run_id = ?
            """,
            [run_id],
        ).fetchall()

        assert rejected_records == [
            (
                source_filename,
                2,
                [RejectReason.REG_DT_MISSING.value],
            )
        ]

        loaded_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM row_audit
            WHERE run_id = ?
              AND disposition = 'LOADED'
            """,
            [run_id],
        ).fetchone()[0]

        rejected_count = len(rejected_records)

        assert loaded_count == 2
        assert rejected_count == 1

        assert (
            dataframe.height
            == loaded_count + rejected_count
        )

        assert source_file.read_bytes() == original_content

    finally:
        connection.close()