"""File-level schema validation for CivicPulse complaint datasets."""

import pandera.polars as pa
import polars as pl
from pandera.errors import SchemaError, SchemaErrors


class FileSchemaError(Exception):
    """Raised when a source file has an unsupported structure."""


COMPLAINT_SCHEMA = pa.DataFrameSchema(
    {
        # Required source columns.
        "COMP_NO": pa.Column(pl.String, nullable=True),
        "REG_DT": pa.Column(pl.String, nullable=True),
        "CLOSE_DT": pa.Column(pl.String, nullable=True),
        "COMP_TYPE": pa.Column(pl.String, nullable=True),
        "ZONE": pa.Column(pl.String, nullable=True),
        "STATUS": pa.Column(pl.String, nullable=True),

        # Optional source columns.
        "SOURCE": pa.Column(
            pl.String,
            nullable=True,
            required=False,
        ),
        "LOCALITY": pa.Column(
            pl.String,
            nullable=True,
            required=False,
        ),
        "RESOLVED_DT": pa.Column(
            pl.String,
            nullable=True,
            required=False,
        ),
    },

    # Preserve source data without correction or removal.
    strict=False,
    coerce=False,
    drop_invalid_rows=False,
)


def validate_file_schema(dataframe: pl.DataFrame) -> pl.DataFrame:
    """Validate the source file structure without modifying its records."""

    try:
        return COMPLAINT_SCHEMA.validate(dataframe)

    except (SchemaError, SchemaErrors):
        raise FileSchemaError(
            "FILE_SCHEMA_UNSUPPORTED"
        ) from None