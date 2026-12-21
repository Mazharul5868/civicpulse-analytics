from pathlib import Path

import polars as pl

from pipeline.schemas import FileSchemaError

VALIDATION_COLUMNS: tuple[str, ...] = (
    "COMP_NO",
    "REG_DT",
    "CLOSE_DT",
    "RESOLVED_DT",
    "COMP_TYPE",
    "ZONE",
    "STATUS",
    "SOURCE",
)


def read_complaint_file(
    file_path: Path,
) -> pl.DataFrame:
    """Read source fields required for validation."""

    headers = pl.read_csv(
        file_path,
        n_rows=0,
        infer_schema=False,
        ignore_errors=False,
    ).columns

    selected_columns = [
        column
        for column in VALIDATION_COLUMNS
        if column in headers
    ]

    if not selected_columns:
        raise FileSchemaError(
            "FILE_SCHEMA_UNSUPPORTED"
        )

    return pl.read_csv(
        file_path,
        columns=selected_columns,
        infer_schema=False,
        ignore_errors=False,
    )