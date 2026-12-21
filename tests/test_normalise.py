import pytest
from pipeline.normalise import (
    normalise_category,
    normalise_row,
    normalise_value,
    validate_category_mappings,
    validate_domain_mappings,
)

from tests.validation_config import (
    DOMAIN_MAPPINGS,
    DOMAIN_VALUES,
    PROVISIONAL_CATEGORY_MAPPINGS,
    PROVISIONAL_STATUS_MAPPINGS,
    PROVISIONAL_ZONE_MAPPINGS,
    RECOGNISED_CATEGORIES,
)

# Category normalisation tests.


@pytest.mark.parametrize(
    "original, expected",
    [
        ("Leakage", "LEAKAGE"),
        ("Leak", "LEAKAGE"),
        ("LEAKAGE.", "LEAKAGE"),
        ("Leakage - Main Line", "LEAKAGE"),
        ("No Water", "NO WATER"),
        ("NO WATER SUPPLY", "NO WATER"),
        ("No supply", "NO WATER"),
        ("Low Pressure", "LOW PRESSURE"),
        ("LOW PR.", "LOW PRESSURE"),
        ("Sewer Overflow", "SEWER OVERFLOW"),
        ("SEWERAGE OVERFLOW", "SEWER OVERFLOW"),
    ],
)
def test_normalise_category_variations(original, expected):
    """Map recognised category variations to standard values."""

    result = normalise_category(
        original,
        PROVISIONAL_CATEGORY_MAPPINGS,
    )

    assert result == expected


@pytest.mark.parametrize(
    "category",
    sorted(RECOGNISED_CATEGORIES),
)
def test_recognised_categories_remain_unchanged(category):
    """Preserve already recognised categories."""

    result = normalise_category(
        category,
        PROVISIONAL_CATEGORY_MAPPINGS,
    )

    assert result == category


@pytest.mark.parametrize(
    "category",
    ["UNKNOWN", "INVALID CATEGORY", "OTHER", "Chamber overflow", "CHAMBER OVERFLOW",],
)
def test_unknown_categories_remain_unchanged(category):
    """Preserve unknown categories for subsequent validation."""

    result = normalise_category(
        category,
        PROVISIONAL_CATEGORY_MAPPINGS,
    )

    assert result == category


@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_categories_remain_unchanged(value):
    """Preserve missing values for required-field validation."""

    result = normalise_category(
        value,
        PROVISIONAL_CATEGORY_MAPPINGS,
    )

    assert result == value


def test_test_category_remains_unchanged():
    """Preserve TEST for subsequent rejection during validation."""

    result = normalise_category(
        "TEST",
        PROVISIONAL_CATEGORY_MAPPINGS,
    )

    assert result == "TEST"


# Zone normalisation tests.


def test_normalise_zone():
    """Standardise recognised zone variations."""

    result = normalise_value(
        "ZONE 7A",
        PROVISIONAL_ZONE_MAPPINGS,
    )

    assert result == "ZONE 7"


# Status normalisation tests.


@pytest.mark.parametrize(
    "original",
    ["IN_PROGRESS", "IN PROGRESS"],
)
def test_normalise_status(original):
    """Standardise recognised in-progress statuses to OPEN."""

    result = normalise_value(
        original,
        PROVISIONAL_STATUS_MAPPINGS,
    )

    assert result == "OPEN"


# Row normalisation tests.


def test_normalise_multiple_fields():
    """Standardise category, zone and status within a single row."""

    row = {
        "COMP_TYPE": "Leakage",
        "ZONE": "ZONE 7A",
        "STATUS": "IN_PROGRESS",
    }

    result, changed_fields = normalise_row(
        row,
        DOMAIN_MAPPINGS,
    )

    assert result == {
        "COMP_TYPE": "LEAKAGE",
        "ZONE": "ZONE 7",
        "STATUS": "OPEN",
    }

    assert changed_fields == (
        "COMP_TYPE",
        "ZONE",
        "STATUS",
    )


def test_normalisation_preserves_original_row():
    """Normalisation must not modify the original source record."""

    row = {
        "COMP_NO": "KJ100001",
        "COMP_TYPE": "Leakage",
        "ZONE": "ZONE 7A",
        "STATUS": "IN PROGRESS",
    }

    original_row = row.copy()

    result, _ = normalise_row(
        row,
        DOMAIN_MAPPINGS,
    )

    assert row == original_row
    assert result is not row
    assert result["COMP_NO"] == row["COMP_NO"]


def test_standardised_row_remains_unchanged():
    """Already standardised rows should not record changes."""

    row = {
        "COMP_TYPE": "LEAKAGE",
        "ZONE": "ZONE 7",
        "STATUS": "OPEN",
    }

    result, changed_fields = normalise_row(
        row,
        DOMAIN_MAPPINGS,
    )

    assert result == row
    assert changed_fields == ()


def test_unknown_and_missing_values_remain_unchanged():
    """Preserve unknown and missing values for validation."""

    row = {
        "COMP_TYPE": "UNKNOWN",
        "ZONE": "ZONE 99",
        "STATUS": None,
    }

    result, changed_fields = normalise_row(
        row,
        DOMAIN_MAPPINGS,
    )

    assert result == row
    assert changed_fields == ()


# Category mapping configuration tests.


def test_valid_category_mappings():
    """Accept internally consistent category mappings."""

    validate_category_mappings(
        PROVISIONAL_CATEGORY_MAPPINGS,
        RECOGNISED_CATEGORIES,
    )


def test_invalid_mapping_target():
    """Prevent mapping to unrecognised categories."""

    mappings = {
        "Leak": "INVALID CATEGORY",
    }

    with pytest.raises(
        ValueError,
        match="Category mapping target is not recognised",
    ):
        validate_category_mappings(
            mappings,
            RECOGNISED_CATEGORIES,
        )


def test_recognised_category_cannot_be_remapped():
    """Prevent transforming an already recognised category."""

    mappings = {
        "LEAKAGE": "NO WATER",
    }

    with pytest.raises(
        ValueError,
        match="A recognised category must not be remapped",
    ):
        validate_category_mappings(
            mappings,
            RECOGNISED_CATEGORIES,
        )


@pytest.mark.parametrize("original", ["", "   "])
def test_missing_mapping_source(original):
    """Reject empty or whitespace-only mapping sources."""

    mappings = {
        original: "LEAKAGE",
    }

    with pytest.raises(
        ValueError,
        match="Category mapping source must be a non-empty string",
    ):
        validate_category_mappings(
            mappings,
            RECOGNISED_CATEGORIES,
        )


# Domain mapping configuration tests.


def test_valid_domain_mappings():
    """Accept valid category, zone and status mappings."""

    validate_domain_mappings(
        DOMAIN_MAPPINGS,
        DOMAIN_VALUES,
    )


@pytest.mark.parametrize(
    "field, mappings",
    [
        ("ZONE", {"ZONE 7A": "ZONE 99"}),
        ("STATUS", {"IN_PROGRESS": "INVALID STATUS"}),
    ],
)
def test_invalid_domain_mapping_target(
    field,
    mappings,
):
    """Reject mappings to unrecognised zone or status values."""

    with pytest.raises(
        ValueError,
        match="Category mapping target is not recognised",
    ):
        validate_domain_mappings(
            {field: mappings},
            DOMAIN_VALUES,
        )


def test_unsupported_mapping_field():
    """Prevent normalisation of unsupported source fields."""

    mappings = {
        "UNKNOWN_FIELD": {
            "original": "standardised",
        },
    }

    with pytest.raises(
        ValueError,
        match="Unsupported mapping field",
    ):
        validate_domain_mappings(
            mappings,
            DOMAIN_VALUES,
        )

def test_normalisation_is_idempotent():
    """Repeated normalisation should not introduce further changes."""

    row = {
        "COMP_TYPE": "Leakage",
        "ZONE": "ZONE 7A",
        "STATUS": "IN_PROGRESS",
    }

    first_result, first_changes = normalise_row(
        row,
        DOMAIN_MAPPINGS,
    )

    second_result, second_changes = normalise_row(
        first_result,
        DOMAIN_MAPPINGS,
    )

    assert first_result == second_result

    assert first_changes == (
        "COMP_TYPE",
        "ZONE",
        "STATUS",
    )

    assert second_changes == ()

def test_normalisation_does_not_create_missing_fields():
    """Do not introduce missing source fields during normalisation."""

    row = {
        "COMP_TYPE": "Leakage",
    }

    result, changed_fields = normalise_row(
        row,
        DOMAIN_MAPPINGS,
    )

    assert result == {
        "COMP_TYPE": "LEAKAGE",
    }

    assert changed_fields == ("COMP_TYPE",)

    assert "ZONE" not in result
    assert "STATUS" not in result

@pytest.mark.parametrize(
    "value",
    [
        123,
        float("nan"),
    ],
)
def test_non_string_values_remain_unchanged(value):
    """Non-string values must not produce transformation metadata."""

    row = {
        "COMP_TYPE": "LEAKAGE",
        "ZONE": "ZONE 7",
        "STATUS": value,
    }

    result, changed_fields = normalise_row(
        row,
        DOMAIN_MAPPINGS,
    )

    assert result["STATUS"] is value
    assert changed_fields == ()