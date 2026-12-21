from datetime import date
from pathlib import Path

import duckdb
import polars as pl
from pipeline.audit import persist_row_audit
from pipeline.batch import process_batch
from pipeline.database import initialise_database
from pipeline.partitions import partition_batch_results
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


def main():

    # Separate demonstration storage from the real warehouse.
    demo_root = Path("data/demo")
    raw_root = demo_root / "raw"
    clean_root = demo_root / "clean"

    raw_root.mkdir(parents=True, exist_ok=True)
    clean_root.mkdir(parents=True, exist_ok=True)

    source_file = raw_root / "complaints_test.csv"

    # Create three synthetic records, including one failing record.
    if not source_file.exists():
        source_file.write_text(
            "COMP_NO,REG_DT,CLOSE_DT,COMP_TYPE,ZONE,STATUS\n"
            "KJ100001,14-03-2026 08:12,,LEAKAGE,ZONE 1,OPEN\n"
            "KJ100002,,,LEAKAGE,ZONE 1,OPEN\n"
            "KJ100003,15-03-2026 09:30,,NO WATER,ZONE 2,OPEN\n",
            encoding="utf-8",
        )

    dataframe = pl.read_csv(
        source_file,
        infer_schema=False,
    )

    with duckdb.connect(
        str(demo_root / "civicpulse_demo.duckdb")
    ) as con:

        initialise_database(con)

        # Register the source file.
        file_id = register_source_file(
            con,
            source_file,
            file_kind="complaints",
            source_month=date(2026, 3, 1),
            raw_root=raw_root,
        )

        # Start the processing run.
        run_id = start_run(
            con,
            file_id=file_id,
            rules_version="synthetic-test",
            code_version="demonstration",
        )

        clean_path = clean_root / f"{run_id}.parquet"

        try:
            # Validate source records.
            results = process_batch(
                dataframe,
                source_filename=source_file.name,
                domain_values=DOMAIN_VALUES,
                complaint_categories=COMPLAINT_CATEGORIES,
            )

            partitions = partition_batch_results(results)

            # Reconcile source records.
            reconciliation = reconcile_batch(
                partitions,
                rows_read=dataframe.height,
                source_filename=source_file.name,
            )

            # Store privacy-safe accepted demonstration records.
            accepted = partitions.accepted.select(
                pl.lit(file_id).alias("file_id"),
                "row_number",
                "standardised_category",
                "standardised_zone",
                "standardised_status",
                "scope",
            )

            accepted.write_parquet(clean_path)

            loaded_count = pl.read_parquet(clean_path).height

            assert loaded_count == reconciliation.rows_accepted

            # Persist the audit outcomes transactionally.
            con.execute("BEGIN TRANSACTION")

            try:
                finish_run(
                    con,
                    run_id=run_id,
                    status="SUCCEEDED",
                    rows_read=reconciliation.rows_read,
                    rows_loaded=loaded_count,
                    rows_set_aside=reconciliation.rows_set_aside,
                )

                persist_row_audit(
                    con,
                    partitions,
                    run_id=run_id,
                    file_id=file_id,
                    rows_read=dataframe.height,
                )

                con.execute("COMMIT")

            except Exception:
                con.execute("ROLLBACK")
                raise

        except Exception:

            clean_path.unlink(missing_ok=True)

            finish_run(
                con,
                run_id=run_id,
                status="FAILED",
                error_code="PUBLICATION_FAILED",
            )

            raise

        # Query the persisted rejection outcomes.
        rejected = con.execute(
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

        assert dataframe.height == loaded_count + len(rejected)

        print(f"Run ID: {run_id}")
        print(f"Source file: {source_file.name}")
        print(f"Rows read: {dataframe.height}")
        print(f"Rows loaded: {loaded_count}")
        print(f"Rows rejected: {len(rejected)}")
        print(f"Clean output: {clean_path}")
        print(f"Rejected records: {rejected}")
        print("Reconciliation successful.")


if __name__ == "__main__":
    main()