from dataclasses import dataclass

from pipeline.partitions import BatchPartitions


class ReconciliationError(Exception):
    """Raised when source records cannot be reconciled."""


@dataclass(frozen=True)
class ReconciliationResult:
    """Store successfully reconciled batch counts."""

    rows_read: int
    rows_accepted: int
    rows_set_aside: int


def reconcile_batch(
    partitions: BatchPartitions,
    *,
    rows_read: int,
    source_filename: str,
) -> ReconciliationResult:
    """Verify that each source record is accounted for exactly once."""

    rows_accepted = partitions.accepted.height
    rows_set_aside = partitions.rejected.height

    # Check that the source row count is valid.
    if rows_read < 0:
        raise ReconciliationError(
            "RECONCILIATION_FAILED: Invalid source row count."
        )

    # Check that the total record counts match.
    if rows_read != rows_accepted + rows_set_aside:
        raise ReconciliationError(
            "RECONCILIATION_FAILED: Row counts do not match."
        )

    # Collect source identity information from both partitions.
    accepted_rows = list(
        partitions.accepted.select(
            "source_filename",
            "row_number",
        ).iter_rows()
    )

    rejected_rows = list(
        partitions.rejected.select(
            "source_filename",
            "row_number",
        ).iter_rows()
    )

    actual_rows = accepted_rows + rejected_rows

    # Define all expected source record identities.
    expected_rows = {
        (source_filename, row_number)
        for row_number in range(1, rows_read + 1)
    }

    # Check for duplicated source records.
    if len(actual_rows) != len(set(actual_rows)):
        raise ReconciliationError(
            "RECONCILIATION_FAILED: Duplicate source rows found."
        )

    # Check for missing rows or incorrect source file references.
    if set(actual_rows) != expected_rows:
        raise ReconciliationError(
            "RECONCILIATION_FAILED: Source row references do not match."
        )

    return ReconciliationResult(
        rows_read=rows_read,
        rows_accepted=rows_accepted,
        rows_set_aside=rows_set_aside,
    )
