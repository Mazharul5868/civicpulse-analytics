from dataclasses import dataclass

import polars as pl

from pipeline.batch import RowValidationResult

OUTCOME_SCHEMA = {
    "source_filename": pl.String,
    "row_number": pl.Int64,
    "disposition": pl.String,
    "reason_codes": pl.List(pl.String),
    "scope": pl.String,
    "standardised_category": pl.String,
    "standardised_zone": pl.String,
    "standardised_status": pl.String,
    "category_normalised": pl.Boolean,
    "changed_fields": pl.List(pl.String),
}

@dataclass(frozen=True)
class BatchPartitions:
    """Represent accepted and rejected validation outcomes."""

    accepted: pl.DataFrame
    rejected: pl.DataFrame

def partition_batch_results(
    results: list[RowValidationResult],
) -> BatchPartitions:
    """Separate processed outcomes into accepted and rejected records."""

    accepted_rows: list[dict] = []
    rejected_rows: list[dict] = []

    for result in results:

        if result.is_valid:
            if result.scope is None:
                raise ValueError(
                    "Accepted record has no analytical scope."
                )

            accepted_rows.append({
                "source_filename": result.source_filename,
                "row_number": result.row_number,
                "disposition": "LOADED",
                "reason_codes": [],
                "scope": result.scope.value,
                "standardised_category": result.standardised_category,
                "standardised_zone": result.standardised_zone,
                "standardised_status": result.standardised_status,
                "category_normalised": result.category_normalised,
                "changed_fields": list(result.changed_fields),
            })

        else:
            if result.scope is not None:
                raise ValueError(
                    "Rejected record cannot have an analytical scope."
                )

            rejected_rows.append({
                "source_filename": result.source_filename,
                "row_number": result.row_number,
                "disposition": "SET_ASIDE",
                "reason_codes": [
                    reason.value for reason in result.reason_codes
                ],
                "scope": None,
                "standardised_category": None,
                "standardised_zone": None,
                "standardised_status": None,
                "category_normalised": False,
                "changed_fields": [],
            })

    return BatchPartitions(
        accepted=pl.DataFrame(
            accepted_rows,
            schema=OUTCOME_SCHEMA,
        ),
        rejected=pl.DataFrame(
            rejected_rows,
            schema=OUTCOME_SCHEMA,
        ),
    )
