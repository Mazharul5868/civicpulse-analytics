import pytest
from pipeline.duplicates import find_exact_duplicate_rows
from pipeline.reason_codes import RejectReason


@pytest.fixture
def complaint_row() -> dict:
    """Return a synthetic complaint record for duplicate testing."""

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

# Test exact duplicates
def test_exact_duplicate_record(complaint_row):
    """Identify a repeated identical source record."""

    records = [
        (1, complaint_row.copy()),
        (2, complaint_row.copy()),
    ]

    duplicates = find_exact_duplicate_rows(records)

    assert duplicates == {
        2: [RejectReason.DUPLICATE_EXACT],
    }

# Test multiple exact duplicates
def test_multiple_exact_duplicates(complaint_row):
    """Identify every redundant copy of the same record."""

    records = [
        (1, complaint_row.copy()),
        (2, complaint_row.copy()),
        (3, complaint_row.copy()),
    ]

    duplicates = find_exact_duplicate_rows(records)

    assert duplicates == {
        2: [RejectReason.DUPLICATE_EXACT],
        3: [RejectReason.DUPLICATE_EXACT],
    }

# Test different complaint references
def test_different_complaint_references(complaint_row):
    """Different complaint references should not be exact duplicates."""

    second_row = complaint_row.copy()
    second_row["COMP_NO"] = "KJ100002"

    records = [
        (1, complaint_row.copy()),
        (2, second_row),
    ]

    duplicates = find_exact_duplicate_rows(records)

    assert duplicates == {}

# Test cross-channel complaints
def test_cross_channel_complaints(complaint_row):
    """Preserve records logged through different reporting channels."""

    second_row = complaint_row.copy()
    second_row["SOURCE"] = "APP"

    records = [
        (1, complaint_row.copy()),
        (2, second_row),
    ]

    duplicates = find_exact_duplicate_rows(records)

    assert duplicates == {}

# Test updated complaint records
def test_updated_complaint_record(complaint_row):
    """Preserve potential updates to an existing complaint."""

    updated_row = complaint_row.copy()
    updated_row["STATUS"] = "CLOSED"
    updated_row["CLOSE_DT"] = "15-03-2026 17:40"

    records = [
        (1, complaint_row.copy()),
        (2, updated_row),
    ]

    duplicates = find_exact_duplicate_rows(records)

    assert duplicates == {}

# Test duplicate detection
def test_duplicate_detection_preserves_source_order(complaint_row):
    """Retain the earliest source row regardless of input ordering."""

    records = [
        (3, complaint_row.copy()),
        (1, complaint_row.copy()),
        (2, complaint_row.copy()),
    ]

    duplicates = find_exact_duplicate_rows(records)

    assert duplicates == {
        2: [RejectReason.DUPLICATE_EXACT],
        3: [RejectReason.DUPLICATE_EXACT],
    }

# Test original record preservation
def test_duplicate_detection_does_not_modify_records(complaint_row):
    """Duplicate detection must not modify or remove source records."""

    records = [
        (1, complaint_row.copy()),
        (2, complaint_row.copy()),
    ]

    original_records = [
        (row_number, row.copy())
        for row_number, row in records
    ]

    find_exact_duplicate_rows(records)

    assert records == original_records

# Test an empty dataset
def test_empty_records():
    """An empty collection should contain no duplicates."""

    duplicates = find_exact_duplicate_rows([])

    assert duplicates == {}
