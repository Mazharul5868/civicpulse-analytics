from enum import StrEnum


class RecordScope(StrEnum):
    """Define the analytical scope of accepted source records."""

    SERVICE_COMPLAINT = "SERVICE_COMPLAINT"
    BILLING = "BILLING"
    TANKER_REQUEST = "TANKER_REQUEST"


def classify_record_scope(
    category: str,
    *,
    complaint_categories: set[str],
) -> RecordScope:
    """Classify the analytical scope of a validated source record."""

    if category == "BILLING":
        return RecordScope.BILLING

    if category == "TANKER REQUEST":
        return RecordScope.TANKER_REQUEST

    if category in complaint_categories:
        return RecordScope.SERVICE_COMPLAINT

    raise ValueError(
        "Complaint category has no recognised analytical scope."
    )