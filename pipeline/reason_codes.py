"""Standard rejection reason codes for the CivicPulse pipeline."""

from enum import StrEnum, unique


@unique
class RejectReason(StrEnum):
    """Identify the reason a source record was rejected."""

    # Row structure.
    ROW_STRUCTURE_INVALID = "ROW_STRUCTURE_INVALID"

    # Complaint identification.
    COMPLAINT_ID_MISSING = "COMPLAINT_ID_MISSING"
    COMPLAINT_ID_INVALID = "COMPLAINT_ID_INVALID"

    # Timestamp validation.
    REG_DT_MISSING = "REG_DT_MISSING"
    REG_DT_INVALID = "REG_DT_INVALID"

    CLOSE_DT_INVALID = "CLOSE_DT_INVALID"
    RESOLVED_DT_INVALID = "RESOLVED_DT_INVALID"

    CLOSE_BEFORE_REG = "CLOSE_BEFORE_REG"
    RESOLVED_BEFORE_REG = "RESOLVED_BEFORE_REG"

    # Domain validation.
    CATEGORY_MISSING = "CATEGORY_MISSING"
    CATEGORY_UNKNOWN = "CATEGORY_UNKNOWN"

    ZONE_UNKNOWN = "ZONE_UNKNOWN"

    STATUS_MISSING = "STATUS_MISSING"
    STATUS_UNKNOWN = "STATUS_UNKNOWN"
    STATUS_TIMESTAMP_CONFLICT = "STATUS_TIMESTAMP_CONFLICT"

    # Duplicate and version validation.
    DUPLICATE_EXACT = "DUPLICATE_EXACT"
    COMPLAINT_VERSION_CONFLICT = "COMPLAINT_VERSION_CONFLICT"

    # Business and reporting validation.
    TEST_RECORD = "TEST_RECORD"
    REPORTING_PERIOD_INVALID = "REPORTING_PERIOD_INVALID"
    SOURCE_UNKNOWN = "SOURCE_UNKNOWN"