import pytest
from pipeline.scope import (
    RecordScope,
    classify_record_scope,
)

from tests.validation_config import COMPLAINT_CATEGORIES

# Service complaint categories.


@pytest.mark.parametrize(
    "category",
    sorted(COMPLAINT_CATEGORIES),
)
def test_service_complaint_scope(category):
    """Classify recognised service complaint categories."""

    scope = classify_record_scope(
        category,
        complaint_categories=COMPLAINT_CATEGORIES,
    )

    assert scope == RecordScope.SERVICE_COMPLAINT


# Categories excluded from complaint measures.


@pytest.mark.parametrize(
    "category, expected_scope",
    [
        ("BILLING", RecordScope.BILLING),
        ("TANKER REQUEST", RecordScope.TANKER_REQUEST),
    ],
)
def test_out_of_scope_categories(category, expected_scope):
    """Classify billing and tanker requests separately."""

    scope = classify_record_scope(
        category,
        complaint_categories=COMPLAINT_CATEGORIES,
    )

    assert scope == expected_scope


# Unrecognised and unstandardised categories.


@pytest.mark.parametrize(
    "category",
    [
        "TEST",
        "Chamber overflow",
        "CHAMBER OVERFLOW",
        "UNKNOWN CATEGORY",
    ],
)
def test_unclassified_categories(category):
    """Prevent unrecognised categories from receiving an analytical scope."""

    with pytest.raises(ValueError):
        classify_record_scope(
            category,
            complaint_categories=COMPLAINT_CATEGORIES,
        )