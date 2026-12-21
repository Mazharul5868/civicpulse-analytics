import polars as pl
import pytest
from pipeline.batch import process_batch, validate_batch
from pipeline.reason_codes import RejectReason
from pipeline.schemas import FileSchemaError
from pipeline.scope import RecordScope

from tests.validation_config import (
    COMPLAINT_CATEGORIES,
    DOMAIN_MAPPINGS,
    DOMAIN_VALUES,
    PROVISIONAL_CATEGORY_MAPPINGS,
)

SOURCE_FILENAME = "complaints_2026_03.csv"


@pytest.fixture
def valid_row() -> dict:
    """Return a valid synthetic complaint record."""

    return {
        "COMP_NO": "KJ100001",
        "REG_DT": "14-03-2026 08:12",
        "CLOSE_DT": "",
        "COMP_TYPE": "LEAKAGE",
        "ZONE": "ZONE 1",
        "STATUS": "OPEN",
        "SOURCE": "PHONE",
        "LOCALITY": "TEST_LOCALITY",
    }


def run_validation(dataframe, **overrides):
    """Run batch validation with the test configuration."""

    configuration = {
        "source_filename": SOURCE_FILENAME,
        "domain_values": DOMAIN_VALUES,
        "domain_mappings": DOMAIN_MAPPINGS,
    }

    configuration.update(overrides)

    return validate_batch(
        dataframe,
        **configuration,
    )


def run_processing(dataframe, **overrides):
    """Run integrated batch processing."""

    configuration = {
        "source_filename": SOURCE_FILENAME,
        "domain_values": DOMAIN_VALUES,
        "complaint_categories": COMPLAINT_CATEGORIES,
        "domain_mappings": DOMAIN_MAPPINGS,
    }

    configuration.update(overrides)

    return process_batch(
        dataframe,
        **configuration,
    )

# Batch validation tests
def test_valid_batch(valid_row):
    """All valid source records should pass validation."""

    second_row = {
        **valid_row,
        "COMP_NO": "KJ100002",
    }

    dataframe = pl.DataFrame([
        valid_row,
        second_row,
    ])

    results = run_validation(dataframe)

    assert len(results) == 2
    assert [result.row_number for result in results] == [1, 2]
    assert all(result.is_valid for result in results)


def test_batch_with_invalid_records(valid_row):
    """Return an outcome for every valid and invalid record."""

    missing_date_row = {
        **valid_row,
        "COMP_NO": "KJ100002",
        "REG_DT": "",
    }

    unknown_zone_row = {
        **valid_row,
        "COMP_NO": "KJ100003",
        "ZONE": "ZONE 99",
    }

    test_row = {
        **valid_row,
        "COMP_NO": "KJ100004",
        "COMP_TYPE": "TEST",
    }

    dataframe = pl.DataFrame([
        valid_row,
        missing_date_row,
        unknown_zone_row,
        test_row,
    ])

    results = run_validation(dataframe)

    assert len(results) == 4

    assert results[0].is_valid
    assert results[0].reason_codes == ()

    assert not results[1].is_valid
    assert results[1].reason_codes == (
        RejectReason.REG_DT_MISSING,
    )

    assert not results[2].is_valid
    assert results[2].reason_codes == (
        RejectReason.ZONE_UNKNOWN,
    )

    assert not results[3].is_valid
    assert results[3].reason_codes == (
        RejectReason.CATEGORY_UNKNOWN,
    )


def test_batch_source_traceability(valid_row):
    """Preserve source filenames and original row numbers."""

    dataframe = pl.DataFrame([
        {
            **valid_row,
            "REG_DT": "",
        }
    ])

    result = run_validation(dataframe)[0]

    assert result.source_filename == SOURCE_FILENAME
    assert result.row_number == 1

    assert result.reason_codes == (
        RejectReason.REG_DT_MISSING,
    )


def test_batch_with_invalid_schema(valid_row):
    """Prevent processing of unsupported file structures."""

    dataframe = pl.DataFrame([valid_row]).drop("REG_DT")

    with pytest.raises(FileSchemaError):
        run_validation(dataframe)


def test_empty_batch(valid_row):
    """Return no outcomes for an empty dataset with a valid schema."""

    dataframe = pl.DataFrame([valid_row]).head(0)

    results = run_validation(dataframe)

    assert results == []


def test_incomplete_domain_configuration(valid_row):
    """Prevent validation with incomplete domain configuration."""

    incomplete_config = {
        "COMP_TYPE": DOMAIN_VALUES["COMP_TYPE"],
    }

    dataframe = pl.DataFrame([valid_row])

    with pytest.raises(
        ValueError,
        match="Incomplete domain configuration",
    ):
        run_validation(
            dataframe,
            domain_values=incomplete_config,
        )

# Original data preservation tests
@pytest.mark.parametrize(
    "runner",
    [run_validation, run_processing],
    ids=["validation", "processing"],
)
def test_batch_preserves_source_data(valid_row, runner):
    """Never modify original records during normalisation or validation."""

    dataframe = pl.DataFrame([
        {
            **valid_row,
            "COMP_TYPE": "Leakage",
            "ZONE": "ZONE 7A",
            "STATUS": "IN_PROGRESS",
        },
        {
            **valid_row,
            "COMP_NO": "KJ100002",
            "COMP_TYPE": "No Water",
            "REG_DT": "",
        },
    ])

    original_dataframe = dataframe.clone()

    runner(dataframe)

    assert dataframe.equals(original_dataframe)

# Duplicate detection and scope classification tests
def test_batch_duplicate_detection(valid_row):
    """Reject subsequent exact source duplicates."""

    dataframe = pl.DataFrame([
        valid_row.copy(),
        valid_row.copy(),
    ])

    results = run_processing(dataframe)

    assert len(results) == 2

    assert results[0].is_valid

    assert (
        results[0].scope
        == RecordScope.SERVICE_COMPLAINT
    )

    assert not results[1].is_valid

    assert results[1].reason_codes == (
        RejectReason.DUPLICATE_EXACT,
    )

    assert results[1].scope is None


def test_batch_scope_classification(valid_row):
    """Classify accepted records according to analytical scope."""

    dataframe = pl.DataFrame([
        valid_row,
        {
            **valid_row,
            "COMP_NO": "KJ100002",
            "COMP_TYPE": "BILLING",
        },
        {
            **valid_row,
            "COMP_NO": "KJ100003",
            "COMP_TYPE": "TANKER REQUEST",
            "ZONE": "ZONE 7A",
        },
        {
            **valid_row,
            "COMP_NO": "KJ100004",
            "COMP_TYPE": "Chamber overflow",
        },
    ])

    results = run_processing(dataframe)

    assert len(results) == 4
    assert all(result.is_valid for result in results[:3])

    assert [result.scope for result in results] == [
        RecordScope.SERVICE_COMPLAINT,
        RecordScope.BILLING,
        RecordScope.TANKER_REQUEST,
        None,
    ]

    assert results[2].standardised_zone == "ZONE 7"

    assert not results[3].is_valid
    assert results[3].reason_codes == (
        RejectReason.CATEGORY_UNKNOWN,
    )
    assert results[3].standardised_category is None


def test_invalid_records_are_not_classified(valid_row):
    """Invalid records retain rejection reasons without analytical scope."""

    invalid_row = {
        **valid_row,
        "COMP_NO": "KJ100002",
        "REG_DT": "",
    }

    dataframe = pl.DataFrame([
        valid_row,
        invalid_row,
        invalid_row.copy(),
    ])

    results = run_processing(dataframe)

    assert len(results) == 3

    assert (
        results[0].scope
        == RecordScope.SERVICE_COMPLAINT
    )

    for result in results[1:]:
        assert not result.is_valid

        assert result.reason_codes == (
            RejectReason.REG_DT_MISSING,
        )

        assert result.scope is None
        assert result.changed_fields == ()


def test_batch_preserves_record_versions(valid_row):
    """Preserve potential complaint updates and cross-channel records."""

    cross_channel_row = {
        **valid_row,
        "SOURCE": "APP",
    }

    updated_row = {
        **valid_row,
        "STATUS": "CLOSED",
        "CLOSE_DT": "15-03-2026 17:40",
    }

    dataframe = pl.DataFrame([
        valid_row,
        cross_channel_row,
        updated_row,
    ])

    results = run_processing(dataframe)

    assert len(results) == 3
    assert all(result.is_valid for result in results)

    assert [
        result.standardised_status
        for result in results
    ] == [
        "OPEN",
        "OPEN",
        "CLOSED",
    ]

# Category normalisation tests
@pytest.mark.parametrize(
    "original, expected",
    [
        ("Leakage", "LEAKAGE"),
        ("No Water", "NO WATER"),
    ],
)
def test_batch_normalises_category(
    valid_row,
    original,
    expected,
):
    """Standardise recognised category variations."""

    dataframe = pl.DataFrame([
        {
            **valid_row,
            "COMP_TYPE": original,
        }
    ])

    result = run_processing(dataframe)[0]

    assert result.is_valid
    assert result.standardised_category == expected
    assert result.category_normalised
    assert result.changed_fields == ("COMP_TYPE",)

    assert result.scope == RecordScope.SERVICE_COMPLAINT


def test_batch_preserves_standard_category(valid_row):
    """Standardised records should not receive transformation metadata."""

    dataframe = pl.DataFrame([valid_row])

    result = run_processing(dataframe)[0]

    assert result.is_valid
    assert result.standardised_category == "LEAKAGE"
    assert result.standardised_zone == "ZONE 1"
    assert result.standardised_status == "OPEN"

    assert not result.category_normalised
    assert result.changed_fields == ()

# Zone and status normalisation tests
@pytest.mark.parametrize(
    "field, original, expected, result_attribute",
    [
        (
            "ZONE",
            "ZONE 7A",
            "ZONE 7",
            "standardised_zone",
        ),
        (
            "STATUS",
            "IN_PROGRESS",
            "OPEN",
            "standardised_status",
        ),
        (
            "STATUS",
            "IN PROGRESS",
            "OPEN",
            "standardised_status",
        ),
    ],
)
def test_batch_normalises_domain_value(
    valid_row,
    field,
    original,
    expected,
    result_attribute,
):
    """Standardise recognised zone and status variations."""

    dataframe = pl.DataFrame([
        {
            **valid_row,
            field: original,
        }
    ])

    result = run_processing(dataframe)[0]

    assert result.is_valid

    assert getattr(
        result,
        result_attribute,
    ) == expected

    assert result.changed_fields == (field,)
    assert not result.category_normalised

# Multiple-field normalisation tests
def test_batch_normalises_all_domains(valid_row):
    """Standardise category, zone and status in the same record."""

    dataframe = pl.DataFrame([
        {
            **valid_row,
            "COMP_TYPE": "Leakage",
            "ZONE": "ZONE 7A",
            "STATUS": "IN_PROGRESS",
        }
    ])

    result = run_processing(dataframe)[0]

    assert result.is_valid

    assert result.standardised_category == "LEAKAGE"
    assert result.standardised_zone == "ZONE 7"
    assert result.standardised_status == "OPEN"

    assert result.category_normalised

    assert result.changed_fields == (
        "COMP_TYPE",
        "ZONE",
        "STATUS",
    )

    assert result.scope == RecordScope.SERVICE_COMPLAINT

# Strict domain rejection tests
@pytest.mark.parametrize(
    "field, value, expected_reason",
    [
        ("COMP_TYPE", "UNKNOWN", RejectReason.CATEGORY_UNKNOWN,),
        ("COMP_TYPE", "TEST", RejectReason.CATEGORY_UNKNOWN,),
        ("COMP_TYPE", "Chamber overflow", RejectReason.CATEGORY_UNKNOWN),
        ("COMP_TYPE", "CHAMBER OVERFLOW", RejectReason.CATEGORY_UNKNOWN),
        ("ZONE", "ZONE 99", RejectReason.ZONE_UNKNOWN,),
        ("STATUS", "INVALID", RejectReason.STATUS_UNKNOWN,),
    ],
)
def test_batch_rejects_unrecognised_domain_values(
    valid_row,
    field,
    value,
    expected_reason,
):
    """Set aside unrecognised values without guessing their meaning."""

    dataframe = pl.DataFrame([
        {
            **valid_row,
            field: value,
        }
    ])

    result = run_processing(dataframe)[0]

    assert not result.is_valid
    assert result.reason_codes == (expected_reason,)

    assert result.scope is None
    assert result.standardised_category is None
    assert result.standardised_zone is None
    assert result.standardised_status is None

    assert not result.category_normalised
    assert result.changed_fields == ()

# Validation and normalisation consistency test
def test_normalisation_does_not_override_validation(valid_row):
    """Standardisable domain values must not repair other invalid fields."""

    dataframe = pl.DataFrame([
        {
            **valid_row,
            "COMP_TYPE": "Leakage",
            "ZONE": "ZONE 7A",
            "STATUS": "IN_PROGRESS",
            "REG_DT": "",
        }
    ])

    result = run_processing(dataframe)[0]

    assert not result.is_valid

    assert result.reason_codes == (
        RejectReason.REG_DT_MISSING,
    )

    assert result.scope is None

    assert result.standardised_category is None
    assert result.standardised_zone is None
    assert result.standardised_status is None

    assert not result.category_normalised
    assert result.changed_fields == ()

# Normalisation and duplicate detection tests
def test_normalisation_does_not_create_exact_duplicates(valid_row):
    """Different raw source values must not become exact duplicates."""

    dataframe = pl.DataFrame([
        {
            **valid_row,
            "COMP_TYPE": "Leakage",
            "ZONE": "ZONE 7A",
            "STATUS": "IN_PROGRESS",
        },
        {
            **valid_row,
            "COMP_TYPE": "LEAKAGE",
            "ZONE": "ZONE 7",
            "STATUS": "OPEN",
        },
    ])

    results = run_processing(dataframe)

    assert len(results) == 2
    assert all(result.is_valid for result in results)

    for result in results:
        assert result.standardised_category == "LEAKAGE"
        assert result.standardised_zone == "ZONE 7"
        assert result.standardised_status == "OPEN"

    assert results[0].changed_fields == (
        "COMP_TYPE",
        "ZONE",
        "STATUS",
    )

    assert results[1].changed_fields == ()


def test_exact_duplicate_is_still_rejected_after_normalisation(
    valid_row,
):
    """Reject exact raw duplicates without recording transformations."""

    row = {
        **valid_row,
        "COMP_TYPE": "Leakage",
        "ZONE": "ZONE 7A",
        "STATUS": "IN_PROGRESS",
    }

    dataframe = pl.DataFrame([
        row,
        row.copy(),
    ])

    results = run_processing(dataframe)

    assert len(results) == 2

    assert results[0].is_valid
    assert results[0].category_normalised

    assert results[0].changed_fields == (
        "COMP_TYPE",
        "ZONE",
        "STATUS",
    )

    assert not results[1].is_valid

    assert results[1].reason_codes == (
        RejectReason.DUPLICATE_EXACT,
    )

    assert results[1].scope is None

    assert results[1].standardised_category is None
    assert results[1].standardised_zone is None
    assert results[1].standardised_status is None

    assert not results[1].category_normalised
    assert results[1].changed_fields == ()

# Configuration compatibility tests
def test_category_only_mapping_remains_supported(valid_row):
    """Preserve compatibility with category-only mapping configuration."""

    dataframe = pl.DataFrame([
        {
            **valid_row,
            "COMP_TYPE": "Leakage",
        }
    ])

    result = run_processing(
        dataframe,
        domain_mappings=None,
        category_mappings=PROVISIONAL_CATEGORY_MAPPINGS,
    )[0]

    assert result.is_valid
    assert result.standardised_category == "LEAKAGE"
    assert result.changed_fields == ("COMP_TYPE",)


def test_conflicting_mapping_configurations(valid_row):
    """Prevent simultaneous use of both mapping interfaces."""

    dataframe = pl.DataFrame([valid_row])

    with pytest.raises(
        ValueError,
        match="Provide either domain mappings or category mappings",
    ):
        run_processing(
            dataframe,
            category_mappings=PROVISIONAL_CATEGORY_MAPPINGS,
        )