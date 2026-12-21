from dataclasses import dataclass, replace

import polars as pl

from pipeline.duplicates import find_exact_duplicate_rows
from pipeline.normalise import (
    normalise_row,
    validate_domain_mappings,
)
from pipeline.reason_codes import RejectReason
from pipeline.schemas import validate_file_schema
from pipeline.scope import (
    RecordScope,
    classify_record_scope,
)
from pipeline.validate import (
    validate_domain_configuration,
    validate_row,
)


@dataclass(frozen=True)
class RowValidationResult:
    """Represent the validation outcome of a source row."""

    source_filename: str
    row_number: int
    reason_codes: tuple[RejectReason, ...]
    scope: RecordScope | None = None

    standardised_category: str | None = None
    category_normalised: bool = False

    standardised_zone: str | None = None
    standardised_status: str | None = None
    changed_fields: tuple[str, ...] = ()

    @property
    def is_valid(self) -> bool:
        """Return whether the row has no rejection reasons."""

        return not self.reason_codes


def validate_batch(
    dataframe: pl.DataFrame,
    *,
    source_filename: str,
    domain_values: dict[str, set[str]],
    category_mappings: dict[str, str] | None = None,
    domain_mappings: dict[str, dict[str, str]] | None = None,
) -> list[RowValidationResult]:
    """Normalise and validate source rows."""

    validate_file_schema(dataframe)

    validate_domain_configuration(domain_values)

    if (
        domain_mappings is not None
        and category_mappings is not None
    ):
        raise ValueError(
            "Provide either domain mappings or category mappings."
        )

    mappings = (
        domain_mappings
        if domain_mappings is not None
        else {"COMP_TYPE": category_mappings or {}}
    )

    validate_domain_mappings(
        mappings,
        domain_values,
    )

    results: list[RowValidationResult] = []

    for row_number, row in enumerate(
        dataframe.iter_rows(named=True),
        start=1,
    ):
        working_row, changed_fields = normalise_row(
            row,
            mappings,
        )

        reasons = validate_row(
            working_row,
            domain_values=domain_values,
        )

        is_valid = not reasons

        results.append(
            RowValidationResult(
                source_filename=source_filename,
                row_number=row_number,
                reason_codes=tuple(reasons),
                standardised_category=(
                    working_row.get("COMP_TYPE")
                    if is_valid else None
                ),
                standardised_zone=(
                    working_row.get("ZONE")
                    if is_valid else None
                ),
                standardised_status=(
                    working_row.get("STATUS")
                    if is_valid else None
                ),
                category_normalised=(
                    is_valid and "COMP_TYPE" in changed_fields
                ),
                changed_fields=(
                    changed_fields if is_valid else ()
                ),
            )
        )

    return results


def process_batch(
    dataframe: pl.DataFrame,
    *,
    source_filename: str,
    domain_values: dict[str, set[str]],
    complaint_categories: set[str],
    category_mappings: dict[str, str] | None = None,
    domain_mappings: dict[str, dict[str, str]] | None = None,
) -> list[RowValidationResult]:
    """Validate, detect exact duplicates and classify accepted rows."""

    results = validate_batch(
        dataframe,
        source_filename=source_filename,
        domain_values=domain_values,
        category_mappings=category_mappings,
        domain_mappings=domain_mappings,
    )

    # Use original source values for exact duplicate detection.
    valid_records = [
        (
            result.row_number,
            original_row,
        )
        for result, original_row in zip(
            results,
            dataframe.iter_rows(named=True),
            strict=True,
        )
        if result.is_valid
    ]

    duplicate_reasons = find_exact_duplicate_rows(
        valid_records
    )

    final_results: list[RowValidationResult] = []

    for result in results:

        if not result.is_valid:
            final_results.append(result)
            continue

        if result.row_number in duplicate_reasons:

            final_results.append(
                replace(
                    result,
                    reason_codes=tuple(
                        duplicate_reasons[result.row_number]
                    ),
                    scope=None,
                    standardised_category=None,
                    standardised_zone=None,
                    standardised_status=None,
                    category_normalised=False,
                    changed_fields=(),
                )
            )

            continue

        category = result.standardised_category

        if category is None:
            raise ValueError(
                "Valid record has no standardised category."
            )

        scope = classify_record_scope(
            category,
            complaint_categories=complaint_categories,
        )

        final_results.append(
            replace(
                result,
                scope=scope,
            )
        )

    return final_results