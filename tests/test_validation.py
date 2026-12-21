import pytest
from pipeline.reason_codes import RejectReason
from pipeline.validate import validate_row

from tests.validation_config import DOMAIN_VALUES

# Test fixtures.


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
    }


@pytest.fixture
def domain_values() -> dict[str, set[str]]:
    """Return an independent recognised domain configuration."""

    return {
        field: values.copy()
        for field, values in DOMAIN_VALUES.items()
    }


def validate_configured_row(
    row,
    domain_values,
):
    """Validate a row using recognised domain configuration."""

    return validate_row(
        row,
        domain_values=domain_values,
    )


# Required and optional field validation tests.


def test_valid_record_without_domain_configuration(valid_row):
    """A valid record should not produce rejection reasons."""

    assert validate_row(valid_row) == []


@pytest.mark.parametrize(
    "field, expected_reason",
    [
        ("COMP_NO", RejectReason.COMPLAINT_ID_MISSING),
        ("REG_DT", RejectReason.REG_DT_MISSING),
        ("COMP_TYPE", RejectReason.CATEGORY_MISSING),
        ("STATUS", RejectReason.STATUS_MISSING),
    ],
)
@pytest.mark.parametrize("missing_value", [None, "", "   "])
def test_missing_required_fields(
    valid_row,
    field,
    expected_reason,
    missing_value,
):
    """Missing mandatory fields produce the correct reason code."""

    valid_row[field] = missing_value

    reasons = validate_row(valid_row)

    assert reasons == [expected_reason]


def test_missing_optional_fields(valid_row):
    """Missing optional fields should not cause rejection."""

    valid_row["ZONE"] = ""
    valid_row["CLOSE_DT"] = ""

    assert validate_row(valid_row) == []


def test_multiple_missing_required_fields(valid_row):
    """Retain all missing-field rejection reasons."""

    valid_row["COMP_NO"] = ""
    valid_row["REG_DT"] = None
    valid_row["COMP_TYPE"] = ""

    reasons = validate_row(valid_row)

    assert len(reasons) == 3

    assert set(reasons) == {
        RejectReason.COMPLAINT_ID_MISSING,
        RejectReason.REG_DT_MISSING,
        RejectReason.CATEGORY_MISSING,
    }


def test_validation_does_not_modify_record(valid_row):
    """Validation must preserve the original source record."""

    valid_row["REG_DT"] = ""

    original_row = valid_row.copy()

    validate_row(valid_row)

    assert valid_row == original_row


# Timestamp format validation tests.


@pytest.mark.parametrize(
    "field, expected_reason",
    [
        ("REG_DT", RejectReason.REG_DT_INVALID),
        ("CLOSE_DT", RejectReason.CLOSE_DT_INVALID),
        ("RESOLVED_DT", RejectReason.RESOLVED_DT_INVALID),
    ],
)
@pytest.mark.parametrize(
    "invalid_date",
    [
        "invalid-date",
        "31-02-2026 08:12",
        "14-03-2026 25:00",
    ],
)
def test_invalid_timestamp_formats(
    valid_row,
    field,
    expected_reason,
    invalid_date,
):
    """Reject invalid timestamp formats."""

    valid_row[field] = invalid_date

    reasons = validate_row(valid_row)

    assert reasons == [expected_reason]


@pytest.mark.parametrize(
    "field",
    ["REG_DT", "CLOSE_DT", "RESOLVED_DT"],
)
@pytest.mark.parametrize(
    "valid_date",
    [
        "14-03-2026 08:12",
        "14/03/26 09:00 AM",
        "2026-03-14T09:00:00",
    ],
)
def test_valid_timestamp_formats(
    valid_row,
    field,
    valid_date,
):
    """Accept supported timestamp formats."""

    valid_row[field] = valid_date

    assert validate_row(valid_row) == []


@pytest.mark.parametrize(
    "field",
    ["CLOSE_DT", "RESOLVED_DT"],
)
@pytest.mark.parametrize("missing_value", [None, "", "   "])
def test_missing_optional_timestamps(
    valid_row,
    field,
    missing_value,
):
    """Missing optional timestamps should not cause rejection."""

    valid_row[field] = missing_value

    assert validate_row(valid_row) == []


# Timestamp consistency validation tests.


@pytest.mark.parametrize(
    "field, expected_reason",
    [
        ("CLOSE_DT", RejectReason.CLOSE_BEFORE_REG),
        ("RESOLVED_DT", RejectReason.RESOLVED_BEFORE_REG),
    ],
)
def test_timestamp_before_registration(
    valid_row,
    field,
    expected_reason,
):
    """Reject closure or resolution before registration."""

    valid_row["REG_DT"] = "14-03-2026 08:12"
    valid_row[field] = "13-03-2026 10:00"

    reasons = validate_row(valid_row)

    assert reasons == [expected_reason]


@pytest.mark.parametrize(
    "field",
    ["CLOSE_DT", "RESOLVED_DT"],
)
@pytest.mark.parametrize(
    "valid_date",
    [
        "14-03-2026 08:12",
        "14-03-2026 12:00",
        "01-04-2026 09:00",
    ],
)
def test_valid_timestamp_order(
    valid_row,
    field,
    valid_date,
):
    """Accept closure and resolution at or after registration."""

    valid_row["REG_DT"] = "14-03-2026 08:12"
    valid_row[field] = valid_date

    assert validate_row(valid_row) == []


def test_multiple_timestamp_consistency_failures(valid_row):
    """Preserve all timestamp consistency failures."""

    valid_row["REG_DT"] = "14-03-2026 08:12"
    valid_row["CLOSE_DT"] = "13-03-2026 10:00"
    valid_row["RESOLVED_DT"] = "12-03-2026 09:00"

    reasons = validate_row(valid_row)

    assert len(reasons) == 2

    assert set(reasons) == {
        RejectReason.CLOSE_BEFORE_REG,
        RejectReason.RESOLVED_BEFORE_REG,
    }


@pytest.mark.parametrize(
    "registration_date, expected_reason",
    [
        (None, RejectReason.REG_DT_MISSING),
        ("invalid-date", RejectReason.REG_DT_INVALID),
    ],
)
def test_skip_consistency_check_if_registration_invalid(
    valid_row,
    registration_date,
    expected_reason,
):
    """Skip timestamp comparisons for invalid registration dates."""

    valid_row["REG_DT"] = registration_date
    valid_row["CLOSE_DT"] = "14-03-2026 12:00"
    valid_row["RESOLVED_DT"] = "14-03-2026 10:00"

    reasons = validate_row(valid_row)

    assert reasons == [expected_reason]


# Domain validation tests.


@pytest.mark.parametrize(
    "field, invalid_value, expected_reason",
    [
        (
            "COMP_TYPE",
            "UNKNOWN CATEGORY",
            RejectReason.CATEGORY_UNKNOWN,
        ),
        (
            "ZONE",
            "ZONE 99",
            RejectReason.ZONE_UNKNOWN,
        ),
        (
            "STATUS",
            "UNKNOWN STATUS",
            RejectReason.STATUS_UNKNOWN,
        ),
    ],
)
def test_unknown_domain_values(
    valid_row,
    domain_values,
    field,
    invalid_value,
    expected_reason,
):
    """Reject unrecognised domain values."""

    valid_row[field] = invalid_value

    reasons = validate_configured_row(
        valid_row,
        domain_values,
    )

    assert reasons == [expected_reason]


@pytest.mark.parametrize(
    "field, recognised_value",
    [
        ("COMP_TYPE", "LEAKAGE"),
        ("COMP_TYPE", "NO WATER"),
        ("COMP_TYPE", "BILLING"),
        ("COMP_TYPE", "TANKER REQUEST"),
        ("ZONE", "ZONE 12"),
        ("ZONE", "ZONE 7"),
        ("STATUS", "OPEN"),
        ("STATUS", "RESOLVED"),
        ("STATUS", "CLOSED"),
    ],
)
def test_recognised_domain_values(
    valid_row,
    domain_values,
    field,
    recognised_value,
):
    """Recognised domain values should pass validation."""

    valid_row[field] = recognised_value

    reasons = validate_configured_row(
        valid_row,
        domain_values,
    )

    assert reasons == []


@pytest.mark.parametrize(
    "field, expected_reasons",
    [
        ("COMP_TYPE", [RejectReason.CATEGORY_MISSING]),
        ("ZONE", []),
        ("STATUS", [RejectReason.STATUS_MISSING]),
    ],
)
def test_missing_domain_values(
    valid_row,
    domain_values,
    field,
    expected_reasons,
):
    """Missing domains should follow required-field rules."""

    valid_row[field] = ""

    reasons = validate_configured_row(
        valid_row,
        domain_values,
    )

    assert reasons == expected_reasons


def test_multiple_unknown_domain_values(
    valid_row,
    domain_values,
):
    """Return all applicable domain rejection reasons."""

    valid_row["COMP_TYPE"] = "UNKNOWN CATEGORY"
    valid_row["ZONE"] = "ZONE 99"
    valid_row["STATUS"] = "UNKNOWN STATUS"

    reasons = validate_configured_row(
        valid_row,
        domain_values,
    )

    assert len(reasons) == 3

    assert set(reasons) == {
        RejectReason.CATEGORY_UNKNOWN,
        RejectReason.ZONE_UNKNOWN,
        RejectReason.STATUS_UNKNOWN,
    }


# Unstandardised domain value tests.


@pytest.mark.parametrize(
    "field, value, expected_reason",
    [
        (
            "COMP_TYPE",
            "TEST",
            RejectReason.CATEGORY_UNKNOWN,
        ),
        (
            "COMP_TYPE",
            "Chamber overflow",
            RejectReason.CATEGORY_UNKNOWN,
        ),
        (
            "COMP_TYPE",
            "Leak",
            RejectReason.CATEGORY_UNKNOWN,
        ),
        (
            "ZONE",
            "ZONE 7A",
            RejectReason.ZONE_UNKNOWN,
        ),
        (
            "STATUS",
            "IN_PROGRESS",
            RejectReason.STATUS_UNKNOWN,
        ),
        (
            "STATUS",
            "IN PROGRESS",
            RejectReason.STATUS_UNKNOWN,
        ),
    ],
)
def test_unstandardised_domain_values(
    valid_row,
    domain_values,
    field,
    value,
    expected_reason,
):
    """Direct validation must not perform domain normalisation."""

    valid_row[field] = value

    reasons = validate_configured_row(
        valid_row,
        domain_values,
    )

    assert reasons == [expected_reason]


# Category domain validation tests.


@pytest.mark.parametrize(
    "category, expected_reasons",
    [
        ("CHAMBER OVERFLOW", [RejectReason.CATEGORY_UNKNOWN]),
        ("SEWER OVERFLOW", []),
        ("Chamber overflow", [RejectReason.CATEGORY_UNKNOWN],),
        ("UNKNOWN", [RejectReason.CATEGORY_UNKNOWN],),
        ("TEST", [RejectReason.CATEGORY_UNKNOWN],),
    ],
)
def test_category_domain_validation(
    valid_row,
    domain_values,
    category,
    expected_reasons,
):
    """Validate recognised and unrecognised complaint categories."""

    valid_row["COMP_TYPE"] = category

    reasons = validate_configured_row(
        valid_row,
        domain_values,
    )

    assert reasons == expected_reasons


# Domain configuration validation tests.


def test_incomplete_domain_configuration(
    valid_row,
    domain_values,
):
    """Reject incomplete domain configurations."""

    domain_values.pop("ZONE")

    with pytest.raises(
        ValueError,
        match="Incomplete domain configuration",
    ):
        validate_configured_row(
            valid_row,
            domain_values,
        )


def test_unsupported_domain_configuration(
    valid_row,
    domain_values,
):
    """Prevent unsupported fields from entering domain validation."""

    domain_values["REG_DT"] = set()

    with pytest.raises(
        ValueError,
        match="Unsupported domain configuration fields",
    ):
        validate_configured_row(
            valid_row,
            domain_values,
        )


# Combined validation rule tests.


def test_multiple_validation_failures(
    valid_row,
    domain_values,
):
    """Collect rejection reasons across different validation rules."""

    valid_row["COMP_NO"] = ""
    valid_row["CLOSE_DT"] = "invalid-date"
    valid_row["RESOLVED_DT"] = "13-03-2026 10:00"
    valid_row["COMP_TYPE"] = "UNKNOWN CATEGORY"
    valid_row["ZONE"] = "ZONE 99"
    valid_row["STATUS"] = "UNKNOWN STATUS"

    reasons = validate_configured_row(
        valid_row,
        domain_values,
    )

    expected_reasons = {
        RejectReason.COMPLAINT_ID_MISSING,
        RejectReason.CLOSE_DT_INVALID,
        RejectReason.RESOLVED_BEFORE_REG,
        RejectReason.CATEGORY_UNKNOWN,
        RejectReason.ZONE_UNKNOWN,
        RejectReason.STATUS_UNKNOWN,
    }

    assert len(reasons) == len(expected_reasons)
    assert set(reasons) == expected_reasons


def test_missing_registration_with_other_failures(
    valid_row,
    domain_values,
):
    """Avoid inappropriate timestamp consistency errors."""

    valid_row["REG_DT"] = ""
    valid_row["CLOSE_DT"] = "13-03-2026 10:00"
    valid_row["ZONE"] = "ZONE 99"

    reasons = validate_configured_row(
        valid_row,
        domain_values,
    )

    expected_reasons = {
        RejectReason.REG_DT_MISSING,
        RejectReason.ZONE_UNKNOWN,
    }

    assert len(reasons) == len(expected_reasons)
    assert set(reasons) == expected_reasons


def test_multiple_failures_do_not_modify_record(
    valid_row,
    domain_values,
):
    """Preserve source records containing multiple failures."""

    valid_row["COMP_NO"] = ""
    valid_row["REG_DT"] = "invalid-date"
    valid_row["ZONE"] = "ZONE 99"

    original_row = valid_row.copy()

    reasons = validate_configured_row(
        valid_row,
        domain_values,
    )

    expected_reasons = {
        RejectReason.COMPLAINT_ID_MISSING,
        RejectReason.REG_DT_INVALID,
        RejectReason.ZONE_UNKNOWN,
    }

    assert len(reasons) == len(expected_reasons)
    assert set(reasons) == expected_reasons

    assert valid_row == original_row


def test_valid_record_passes_all_validation_rules(
    valid_row,
    domain_values,
):
    """A valid record should pass all configured validation rules."""

    reasons = validate_configured_row(
        valid_row,
        domain_values,
    )

    assert reasons == []