COMPLAINT_CATEGORIES: set[str] = {
    "LEAKAGE",
    "NO WATER",
    "LOW PRESSURE",
    "SEWER OVERFLOW",
    "CONTAMINATED WATER",
    "METER FAULT",
}


OUT_OF_SCOPE_CATEGORIES: set[str] = {
    "BILLING",
    "TANKER REQUEST",
}


RECOGNISED_CATEGORIES: set[str] = (
    COMPLAINT_CATEGORIES | OUT_OF_SCOPE_CATEGORIES
)


RECOGNISED_ZONES: set[str] = {
    f"ZONE {number}" for number in range(1, 13)
}


RECOGNISED_STATUSES: set[str] = {
    "OPEN",
    "RESOLVED",
    "CLOSED",
}


DOMAIN_VALUES: dict[str, set[str]] = {
    "COMP_TYPE": RECOGNISED_CATEGORIES,
    "ZONE": RECOGNISED_ZONES,
    "STATUS": RECOGNISED_STATUSES,
}


PROVISIONAL_CATEGORY_MAPPINGS: dict[str, str] = {
    "Leakage": "LEAKAGE",
    "Leak": "LEAKAGE",
    "LEAKAGE.": "LEAKAGE",
    "Leakage - Main Line": "LEAKAGE",
    "No Water": "NO WATER",
    "NO WATER SUPPLY": "NO WATER",
    "No supply": "NO WATER",
    "Low Pressure": "LOW PRESSURE",
    "LOW PR.": "LOW PRESSURE",
    "Sewer Overflow": "SEWER OVERFLOW",
    "SEWERAGE OVERFLOW": "SEWER OVERFLOW",
}


PROVISIONAL_ZONE_MAPPINGS: dict[str, str] = {
    "ZONE 7A": "ZONE 7",
}


PROVISIONAL_STATUS_MAPPINGS: dict[str, str] = {
    "IN_PROGRESS": "OPEN",
    "IN PROGRESS": "OPEN",
}


DOMAIN_MAPPINGS: dict[str, dict[str, str]] = {
    "COMP_TYPE": PROVISIONAL_CATEGORY_MAPPINGS,
    "ZONE": PROVISIONAL_ZONE_MAPPINGS,
    "STATUS": PROVISIONAL_STATUS_MAPPINGS,
}