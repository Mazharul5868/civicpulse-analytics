from pipeline.reason_codes import RejectReason


def find_exact_duplicate_rows(
    records: list[tuple[int, dict]],
) -> dict[int, list[RejectReason]]:
    """Identify redundant identical records within a source file."""

    seen_records: set[tuple] = set()
    duplicates: dict[int, list[RejectReason]] = {}

    for row_number, row in sorted(
        records,
        key=lambda record: record[0],
    ):
        record_key = tuple(sorted(row.items()))

        if record_key in seen_records:
            duplicates[row_number] = [
                RejectReason.DUPLICATE_EXACT
            ]
        else:
            seen_records.add(record_key)

    return duplicates