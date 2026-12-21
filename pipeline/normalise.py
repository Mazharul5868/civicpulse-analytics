"""Standardise configured source domain values without modifying raw data."""


def normalise_value(
    value: object,
    mappings: dict[str, str],
) -> object:
    """Map recognised source variations to standard values."""

    if not isinstance(value, str):
        return value

    return mappings.get(value, value)


def normalise_category(
    value: object,
    category_mappings: dict[str, str],
) -> object:
    """Normalise a complaint category."""

    return normalise_value(
        value,
        category_mappings,
    )


def normalise_row(
    row: dict,
    domain_mappings: dict[str, dict[str, str]],
) -> tuple[dict, tuple[str, ...]]:
    """Normalise configured fields without modifying source data."""

    working_row = row.copy()
    changed_fields: list[str] = []

    for field, mappings in domain_mappings.items():
        original_value = row.get(field)

        # Only string values are eligible for domain normalisation.
        if not isinstance(original_value, str):
            continue

        standardised_value = normalise_value(
            original_value,
            mappings,
        )

        if standardised_value != original_value:
            working_row[field] = standardised_value
            changed_fields.append(field)

    return working_row, tuple(changed_fields)


def validate_category_mappings(
    category_mappings: dict[str, str],
    recognised_categories: set[str],
) -> None:
    """Ensure mapping sources and targets are valid."""

    for original, standardised in category_mappings.items():

        if not isinstance(original, str) or not original.strip():
            raise ValueError(
                "Category mapping source must be a non-empty string."
            )

        if (
            not isinstance(standardised, str)
            or standardised not in recognised_categories
        ):
            raise ValueError(
                "Category mapping target is not recognised."
            )

        if original in recognised_categories:
            raise ValueError(
                "A recognised category must not be remapped."
            )


def validate_domain_mappings(
    domain_mappings: dict[str, dict[str, str]],
    domain_values: dict[str, set[str]],
) -> None:
    """Validate mappings against recognised domain configurations."""

    for field, mappings in domain_mappings.items():

        if field not in domain_values:
            raise ValueError(
                f"Unsupported mapping field: {field}"
            )

        validate_category_mappings(
            mappings,
            domain_values[field],
        )