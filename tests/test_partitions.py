import polars as pl
import pytest
from pipeline.batch import RowValidationResult
from pipeline.partitions import partition_batch_results
from pipeline.reason_codes import RejectReason
from pipeline.scope import RecordScope

SOURCE_FILENAME = "complaints_2026_03.csv"


@pytest.fixture
def batch_results() -> list[RowValidationResult]:
    """Return synthetic processed validation outcomes."""

    return [
        RowValidationResult(
            source_filename=SOURCE_FILENAME,
            row_number=1,
            reason_codes=(),
            scope=RecordScope.SERVICE_COMPLAINT,
            standardised_category="LEAKAGE",
            standardised_zone="ZONE 7",
            standardised_status="OPEN",
            category_normalised=True,
            changed_fields=(
                "COMP_TYPE",
                "ZONE",
                "STATUS",
            ),
        ),
        RowValidationResult(
            source_filename=SOURCE_FILENAME,
            row_number=2,
            reason_codes=(
                RejectReason.REG_DT_MISSING,
            ),
        ),
        RowValidationResult(
            source_filename=SOURCE_FILENAME,
            row_number=3,
            reason_codes=(),
            scope=RecordScope.TANKER_REQUEST,
            standardised_category="TANKER REQUEST",
            standardised_zone="ZONE 2",
            standardised_status="OPEN",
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


# Test accepted and rejected separation.


def test_partition_mixed_records(batch_results):
    """Separate accepted and rejected records correctly."""

    partitions = partition_batch_results(batch_results)

    assert partitions.accepted.height == 2
    assert partitions.rejected.height == 2

    assert partitions.accepted["row_number"].to_list() == [
        1, 3
    ]

    assert partitions.rejected["row_number"].to_list() == [
        2, 4
    ]

    assert partitions.accepted["disposition"].to_list() == [
        "LOADED",
        "LOADED",
    ]

    assert partitions.rejected["disposition"].to_list() == [
        "SET_ASIDE",
        "SET_ASIDE",
    ]

    assert (
        partitions.accepted.height
        + partitions.rejected.height
        == len(batch_results)
    )


# Test rejection reason preservation.


def test_partition_preserves_rejection_reasons(batch_results):
    """Preserve all rejection reasons for each failing record."""

    partitions = partition_batch_results(batch_results)

    rejected_row = partitions.rejected.filter(
        pl.col("row_number") == 4
    )

    assert rejected_row.height == 1

    assert rejected_row["reason_codes"].to_list() == [
        [
            RejectReason.CATEGORY_UNKNOWN.value,
            RejectReason.ZONE_UNKNOWN.value,
        ]
    ]


# Test source traceability.


def test_partition_preserves_source_traceability(batch_results):
    """Preserve original source filenames and row positions."""

    partitions = partition_batch_results(batch_results)

    rejected_row = partitions.rejected.filter(
        pl.col("row_number") == 2
    )

    result = rejected_row.row(0, named=True)

    assert result["source_filename"] == SOURCE_FILENAME
    assert result["row_number"] == 2

    assert result["reason_codes"] == [
        RejectReason.REG_DT_MISSING.value,
    ]


# Test an entirely accepted batch.


def test_partition_all_accepted(batch_results):
    """Handle a batch containing only accepted records."""

    accepted_results = [
        result
        for result in batch_results
        if result.is_valid
    ]

    partitions = partition_batch_results(accepted_results)

    assert partitions.accepted.height == 2
    assert partitions.rejected.height == 0

    assert partitions.accepted["scope"].to_list() == [
        RecordScope.SERVICE_COMPLAINT.value,
        RecordScope.TANKER_REQUEST.value,
    ]

    assert partitions.accepted["reason_codes"].to_list() == [
        [],
        [],
    ]


# Test an entirely rejected batch.


def test_partition_all_rejected(batch_results):
    """Handle a batch containing only rejected records."""

    rejected_results = [
        result
        for result in batch_results
        if not result.is_valid
    ]

    partitions = partition_batch_results(rejected_results)

    assert partitions.accepted.height == 0
    assert partitions.rejected.height == 2

    assert partitions.rejected["scope"].null_count() == 2


# Test an empty batch.


def test_partition_empty_batch():
    """Return empty DataFrames with a consistent output schema."""

    partitions = partition_batch_results([])

    expected_schema = {
        "source_filename": pl.String,
        "row_number": pl.Int64,
        "disposition": pl.String,
        "reason_codes": pl.List(pl.String),
        "scope": pl.String,
        "standardised_category": pl.String,
        "standardised_zone": pl.String,
        "standardised_status": pl.String,
        "category_normalised": pl.Boolean,
        "changed_fields": pl.List(pl.String),
    }

    assert partitions.accepted.height == 0
    assert partitions.rejected.height == 0

    assert dict(partitions.accepted.schema) == expected_schema
    assert dict(partitions.rejected.schema) == expected_schema


# Test unclassified validation outcomes.


def test_partition_rejects_unclassified_outcome():
    """Prevent unfinished validation results from being accepted."""

    result = RowValidationResult(
        source_filename=SOURCE_FILENAME,
        row_number=1,
        reason_codes=(),
        scope=None,
    )

    with pytest.raises(ValueError):
        partition_batch_results([result])


# Test inconsistent rejection outcomes.


def test_partition_rejects_inconsistent_outcome():
    """Prevent rejected records from receiving analytical scope."""

    result = RowValidationResult(
        source_filename=SOURCE_FILENAME,
        row_number=1,
        reason_codes=(
            RejectReason.DUPLICATE_EXACT,
        ),
        scope=RecordScope.SERVICE_COMPLAINT,
    )

    with pytest.raises(ValueError):
        partition_batch_results([result])


# Test multiple-field normalisation metadata.


def test_partition_preserves_normalisation_metadata(batch_results):
    """Preserve all standardised values and changed fields."""

    partitions = partition_batch_results(batch_results)

    accepted_row = partitions.accepted.filter(
        pl.col("row_number") == 1
    )

    row = accepted_row.row(0, named=True)

    assert row["standardised_category"] == "LEAKAGE"
    assert row["standardised_zone"] == "ZONE 7"
    assert row["standardised_status"] == "OPEN"

    assert row["category_normalised"] is True

    assert row["changed_fields"] == [
        "COMP_TYPE",
        "ZONE",
        "STATUS",
    ]


# Test accepted records without normalisation.


def test_partition_preserves_unchanged_record(batch_results):
    """Accepted records without transformations retain empty metadata."""

    partitions = partition_batch_results(batch_results)

    accepted_row = partitions.accepted.filter(
        pl.col("row_number") == 3
    )

    row = accepted_row.row(0, named=True)

    assert row["standardised_category"] == "TANKER REQUEST"
    assert row["standardised_zone"] == "ZONE 2"
    assert row["standardised_status"] == "OPEN"

    assert row["category_normalised"] is False
    assert row["changed_fields"] == []


# Test normalisation outside the complaint category.


@pytest.mark.parametrize(
    "changed_field",
    ["ZONE", "STATUS"],
)
def test_partition_preserves_non_category_normalisation(
    changed_field,
):
    """Track zone or status changes independently of category changes."""

    result = RowValidationResult(
        source_filename=SOURCE_FILENAME,
        row_number=1,
        reason_codes=(),
        scope=RecordScope.SERVICE_COMPLAINT,
        standardised_category="LEAKAGE",
        standardised_zone="ZONE 7",
        standardised_status="OPEN",
        category_normalised=False,
        changed_fields=(changed_field,),
    )

    partitions = partition_batch_results([result])

    row = partitions.accepted.row(0, named=True)

    assert row["standardised_category"] == "LEAKAGE"
    assert row["standardised_zone"] == "ZONE 7"
    assert row["standardised_status"] == "OPEN"

    assert row["category_normalised"] is False
    assert row["changed_fields"] == [changed_field]


# Test rejected records have no normalisation metadata.


def test_rejected_partition_has_no_normalisation(batch_results):
    """Rejected rows must not contain successful transformations."""

    partitions = partition_batch_results(batch_results)

    for row in partitions.rejected.iter_rows(named=True):

        assert row["standardised_category"] is None
        assert row["standardised_zone"] is None
        assert row["standardised_status"] is None

        assert row["category_normalised"] is False
        assert row["changed_fields"] == []

        assert row["scope"] is None
        assert len(row["reason_codes"]) > 0