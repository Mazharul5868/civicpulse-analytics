import polars as pl
import pytest
from pipeline.batch import RowValidationResult, process_batch
from pipeline.partitions import (
    BatchPartitions,
    partition_batch_results,
)
from pipeline.reason_codes import RejectReason
from pipeline.reconciliation import (
    ReconciliationError,
    reconcile_batch,
)
from pipeline.scope import RecordScope

from tests.validation_config import (
    COMPLAINT_CATEGORIES,
    DOMAIN_MAPPINGS,
    DOMAIN_VALUES,
)

SOURCE_FILENAME = "complaints_2026_03.csv"


@pytest.fixture
def batch_partitions() -> BatchPartitions:
    """Return two accepted and two rejected source records."""

    results = [
        RowValidationResult(
            source_filename=SOURCE_FILENAME,
            row_number=1,
            reason_codes=(),
            scope=RecordScope.SERVICE_COMPLAINT,
        ),
        RowValidationResult(
            source_filename=SOURCE_FILENAME,
            row_number=2,
            reason_codes=(RejectReason.REG_DT_MISSING,),
        ),
        RowValidationResult(
            source_filename=SOURCE_FILENAME,
            row_number=3,
            reason_codes=(),
            scope=RecordScope.TANKER_REQUEST,
        ),
        RowValidationResult(
            source_filename=SOURCE_FILENAME,
            row_number=4,
            reason_codes=(
                RejectReason.CATEGORY_UNKNOWN,
                RejectReason.ZONE_UNKNOWN,
            ),
        ),
    ]

    return partition_batch_results(results)

# Test successful reconciliation
def test_successful_reconciliation(batch_partitions):
    """All source records should be accounted for."""

    result = reconcile_batch(
        batch_partitions,
        rows_read=4,
        source_filename=SOURCE_FILENAME,
    )

    assert result.rows_read == 4
    assert result.rows_accepted == 2
    assert result.rows_set_aside == 2

# Test incorrect row counts
def test_reconciliation_count_mismatch(batch_partitions):
    """Prevent reconciliation when source row counts do not match."""

    with pytest.raises(ReconciliationError):
        reconcile_batch(
            batch_partitions,
            rows_read=5,
            source_filename=SOURCE_FILENAME,
        )

# Test duplicate or missing source rows
def test_reconciliation_duplicate_source_row(batch_partitions):
    """Detect duplicate source rows even when total counts match."""

    invalid_accepted = (
        batch_partitions.accepted.with_columns(
            pl.Series(
                "row_number",
                [1, 2],
                dtype=pl.Int64,
            )
        )
    )

    invalid_partitions = BatchPartitions(
        accepted=invalid_accepted,
        rejected=batch_partitions.rejected,
    )

    with pytest.raises(ReconciliationError):
        reconcile_batch(
            invalid_partitions,
            rows_read=4,
            source_filename=SOURCE_FILENAME,
        )

# Test incorrect source filename
def test_reconciliation_wrong_source_file(batch_partitions):
    """Prevent records from another file entering reconciliation."""

    invalid_rejected = (
        batch_partitions.rejected.with_columns(
            pl.lit("another_file.csv").alias("source_filename")
        )
    )

    invalid_partitions = BatchPartitions(
        accepted=batch_partitions.accepted,
        rejected=invalid_rejected,
    )

    with pytest.raises(ReconciliationError):
        reconcile_batch(
            invalid_partitions,
            rows_read=4,
            source_filename=SOURCE_FILENAME,
        )

# Test entirely accepted and rejected batches
@pytest.mark.parametrize("accepted", [True, False])
def test_reconciliation_single_disposition(accepted):
    """Reconcile batches containing only one record disposition."""

    results = [
        RowValidationResult(
            source_filename=SOURCE_FILENAME,
            row_number=row_number,
            reason_codes=(
                ()
                if accepted
                else (RejectReason.REG_DT_MISSING,)
            ),
            scope=(
                RecordScope.SERVICE_COMPLAINT
                if accepted
                else None
            ),
        )
        for row_number in range(1, 3)
    ]

    partitions = partition_batch_results(results)

    result = reconcile_batch(
        partitions,
        rows_read=2,
        source_filename=SOURCE_FILENAME,
    )

    assert result.rows_accepted == (2 if accepted else 0)
    assert result.rows_set_aside == (0 if accepted else 2)

# Test empty batch reconciliation
def test_reconciliation_empty_batch():
    """An empty batch should reconcile to zero records."""

    partitions = partition_batch_results([])

    result = reconcile_batch(
        partitions,
        rows_read=0,
        source_filename=SOURCE_FILENAME,
    )

    assert result.rows_read == 0
    assert result.rows_accepted == 0
    assert result.rows_set_aside == 0

# Test invalid source row count
def test_reconciliation_negative_row_count(batch_partitions):
    """Reject invalid negative source row counts."""

    with pytest.raises(ReconciliationError):
        reconcile_batch(
            batch_partitions,
            rows_read=-1,
            source_filename=SOURCE_FILENAME,
        )


def test_complete_batch_reconciliation():
    """Reconcile a batch after validation and duplicate detection."""

    valid_row = {
        "COMP_NO": "KJ100001",
        "REG_DT": "14-03-2026 08:12",
        "CLOSE_DT": "",
        "COMP_TYPE": "LEAKAGE",
        "ZONE": "ZONE 1",
        "STATUS": "OPEN",
        "SOURCE": "PHONE",
    }

    invalid_row = {
        **valid_row,
        "COMP_NO": "KJ100002",
        "REG_DT": "",
    }

    tanker_row = {
        **valid_row,
        "COMP_NO": "KJ100003",
        "COMP_TYPE": "TANKER REQUEST",
    }

    dataframe = pl.DataFrame([
        valid_row,
        valid_row.copy(),
        invalid_row,
        tanker_row,
    ])

    results = process_batch(
        dataframe,
        source_filename=SOURCE_FILENAME,
        domain_values=DOMAIN_VALUES,
        complaint_categories=COMPLAINT_CATEGORIES,
        domain_mappings=DOMAIN_MAPPINGS,
    )

    partitions = partition_batch_results(results)

    reconciliation = reconcile_batch(
        partitions,
        rows_read=dataframe.height,
        source_filename=SOURCE_FILENAME,
    )

    assert reconciliation.rows_read == 4
    assert reconciliation.rows_accepted == 2
    assert reconciliation.rows_set_aside == 2

    assert partitions.accepted["row_number"].to_list() == [1, 4]

    assert partitions.rejected["reason_codes"].to_list() == [
        ["DUPLICATE_EXACT"],
        ["REG_DT_MISSING"],
    ]
