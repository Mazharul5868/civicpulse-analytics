from datetime import datetime

from pipeline.reason_codes import RejectReason

REQUIRED_FIELDS: dict[str, RejectReason] = {
    "COMP_NO": RejectReason.COMPLAINT_ID_MISSING,
    "REG_DT": RejectReason.REG_DT_MISSING,
    "COMP_TYPE": RejectReason.CATEGORY_MISSING,
    "STATUS": RejectReason.STATUS_MISSING,
}


TIMESTAMP_FIELDS: dict[str, RejectReason] = {
    "REG_DT": RejectReason.REG_DT_INVALID,
    "CLOSE_DT": RejectReason.CLOSE_DT_INVALID,
    "RESOLVED_DT": RejectReason.RESOLVED_DT_INVALID,
}


# Provisional timestamp formats observed in the source data.
TIMESTAMP_FORMATS: tuple[str, ...] = (
    "%d-%m-%Y %H:%M",
    "%d/%m/%y %I:%M %p",
    "%Y-%m-%dT%H:%M:%S",
)


TIMESTAMP_CONSISTENCY_FIELDS: dict[str, RejectReason] = {
    "CLOSE_DT": RejectReason.CLOSE_BEFORE_REG,
    "RESOLVED_DT": RejectReason.RESOLVED_BEFORE_REG,
}


DOMAIN_FIELDS: dict[str, RejectReason] = {
    "COMP_TYPE": RejectReason.CATEGORY_UNKNOWN,
    "ZONE": RejectReason.ZONE_UNKNOWN,
    "STATUS": RejectReason.STATUS_UNKNOWN,
}


def is_missing(value: object) -> bool:
    """Check whether a value is null, empty or whitespace."""

    return value is None or (
        isinstance(value, str) and not value.strip()
    )


def parse_timestamp(value: object) -> datetime | None:
    """Parse a timestamp using supported source formats."""

    if is_missing(value) or not isinstance(value, str):
        return None

    for date_format in TIMESTAMP_FORMATS:
        try:
            return datetime.strptime(
                value.strip(),
                date_format,
            )
        except ValueError:
            continue

    return None


def validate_required_fields(row: dict) -> list[RejectReason]:
    """Return rejection reasons for missing required fields."""

    reasons: list[RejectReason] = []

    for field, reason in REQUIRED_FIELDS.items():
        if is_missing(row.get(field)):
            reasons.append(reason)

    return reasons


def validate_timestamp_formats(row: dict) -> list[RejectReason]:
    """Validate all non-missing timestamp values."""

    reasons: list[RejectReason] = []

    for field, reason in TIMESTAMP_FIELDS.items():
        value = row.get(field)

        if is_missing(value):
            continue

        if parse_timestamp(value) is None:
            reasons.append(reason)

    return reasons


def validate_timestamp_consistency(
    row: dict,
) -> list[RejectReason]:
    """Ensure closure and resolution do not precede registration."""

    reasons: list[RejectReason] = []

    registered_at = parse_timestamp(row.get("REG_DT"))

    if registered_at is None:
        return reasons

    for field, reason in TIMESTAMP_CONSISTENCY_FIELDS.items():
        timestamp = parse_timestamp(row.get(field))

        if timestamp is None:
            continue

        if timestamp < registered_at:
            reasons.append(reason)

    return reasons


def validate_domain_configuration(
    domain_values: dict[str, set[str]],
) -> None:
    """Ensure recognised domain configuration is complete."""

    expected_fields = set(DOMAIN_FIELDS)

    if not expected_fields.issubset(domain_values):
        raise ValueError(
            "Incomplete domain configuration."
        )

    if set(domain_values) != expected_fields:
        raise ValueError(
            "Unsupported domain configuration fields."
        )


def validate_domain_values(
    row: dict,
    domain_values: dict[str, set[str]],
) -> list[RejectReason]:
    """Validate complaint categories, zones and statuses."""

    reasons: list[RejectReason] = []

    for field, reason in DOMAIN_FIELDS.items():
        value = row.get(field)

        if is_missing(value):
            continue

        if (
            not isinstance(value, str)
            or value not in domain_values[field]
        ):
            reasons.append(reason)

    return reasons


def validate_row(
    row: dict,
    *,
    domain_values: dict[str, set[str]] | None = None,
) -> list[RejectReason]:
    """Validate a complaint record without modifying source values."""

    if domain_values is not None:
        validate_domain_configuration(domain_values)

    reasons: list[RejectReason] = []

    reasons.extend(validate_required_fields(row))
    reasons.extend(validate_timestamp_formats(row))
    reasons.extend(validate_timestamp_consistency(row))

    if domain_values is not None:
        reasons.extend(
            validate_domain_values(
                row,
                domain_values,
            )
        )

    return reasons