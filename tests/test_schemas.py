import polars as pl
import pytest
from pipeline.schemas import (
    FileSchemaError,
    validate_file_schema,
)


@pytest.fixture
def valid_dataframe() -> pl.DataFrame:
    """Return a synthetic complaint dataset."""

    return pl.DataFrame(
        {
            "COMP_NO": ["KJ100001"],
            "REG_DT": ["14-03-2026 08:12"],
            "CLOSE_DT": [""],
            "COMP_TYPE": ["LEAKAGE"],
            "ZONE": ["ZONE 1"],
            "STATUS": ["OPEN"],
            "SOURCE": ["PHONE"],
            "LOCALITY": ["TEST_LOCALITY"],
        }
    )


# Valid file structure.


def test_valid_file_schema(valid_dataframe):
    """A supported file structure should pass schema validation."""

    result = validate_file_schema(valid_dataframe)

    assert result.equals(valid_dataframe)


# Missing required columns.


@pytest.mark.parametrize(
    "column",
    [
        "COMP_NO",
        "REG_DT",
        "CLOSE_DT",
        "COMP_TYPE",
        "ZONE",
        "STATUS",
    ],
)
def test_missing_required_column(valid_dataframe, column):
    """Reject file structures with missing required columns."""

    invalid_dataframe = valid_dataframe.drop(column)

    with pytest.raises(
        FileSchemaError,
        match="FILE_SCHEMA_UNSUPPORTED",
    ):
        validate_file_schema(invalid_dataframe)


# Missing historical resolution column.


def test_missing_resolution_column(valid_dataframe):
    """Allow historical files without a resolution timestamp column."""

    assert "RESOLVED_DT" not in valid_dataframe.columns

    result = validate_file_schema(valid_dataframe)

    assert result.equals(valid_dataframe)


# Missing optional columns.


@pytest.mark.parametrize(
    "column",
    ["SOURCE", "LOCALITY"],
)
def test_missing_optional_column(valid_dataframe, column):
    """Allow supported files without optional source columns."""

    dataframe = valid_dataframe.drop(column)

    result = validate_file_schema(dataframe)

    assert result.equals(dataframe)


# Present optional resolution column.


def test_present_resolution_column(valid_dataframe):
    """Accept files containing a resolution timestamp column."""

    dataframe = valid_dataframe.with_columns(
        pl.lit("15-03-2026 10:00").alias("RESOLVED_DT")
    )

    result = validate_file_schema(dataframe)

    assert result.equals(dataframe)


# Incorrect required-column data type.


def test_invalid_column_type(valid_dataframe):
    """Reject unexpected types without automatic coercion."""

    invalid_dataframe = valid_dataframe.with_columns(
        pl.lit(123).alias("COMP_NO")
    )

    with pytest.raises(
        FileSchemaError,
        match="FILE_SCHEMA_UNSUPPORTED",
    ):
        validate_file_schema(invalid_dataframe)


# Incorrect optional-column data type.


def test_invalid_optional_column_type(valid_dataframe):
    """Optional columns must have supported types when present."""

    invalid_dataframe = valid_dataframe.with_columns(
        pl.lit(123).alias("SOURCE")
    )

    with pytest.raises(
        FileSchemaError,
        match="FILE_SCHEMA_UNSUPPORTED",
    ):
        validate_file_schema(invalid_dataframe)


# Missing individual row values.


def test_schema_allows_missing_row_values(valid_dataframe):
    """Preserve missing row values for individual validation."""

    dataframe = valid_dataframe.with_columns(
        pl.lit(None, dtype=pl.String).alias("REG_DT")
    )

    result = validate_file_schema(dataframe)

    assert result["REG_DT"].null_count() == 1
    assert result.height == 1


# Additional source columns.


def test_schema_preserves_additional_columns(valid_dataframe):
    """Allow additional source columns without removing them."""

    dataframe = valid_dataframe.with_columns(
        pl.lit("ADDITIONAL_VALUE").alias("EXTRA_FIELD")
    )

    result = validate_file_schema(dataframe)

    assert "EXTRA_FIELD" in result.columns
    assert result.equals(dataframe)


# Empty dataset.


def test_empty_dataframe_with_valid_schema(valid_dataframe):
    """Accept an empty dataset when its structure is supported."""

    dataframe = valid_dataframe.head(0)

    result = validate_file_schema(dataframe)

    assert result.height == 0
    assert result.schema == dataframe.schema


# Original record preservation.


def test_schema_preserves_all_source_rows(valid_dataframe):
    """Preserve valid and invalid row values without dropping records."""

    missing_date_dataframe = valid_dataframe.with_columns(
        pl.lit(None, dtype=pl.String).alias("REG_DT")
    )

    invalid_date_dataframe = valid_dataframe.with_columns(
        pl.lit("invalid-date").alias("REG_DT")
    )

    dataframe = pl.concat([
        valid_dataframe,
        missing_date_dataframe,
        invalid_date_dataframe,
    ])

    original_dataframe = dataframe.clone()

    result = validate_file_schema(dataframe)

    assert result.height == 3
    assert result.equals(original_dataframe)
    assert dataframe.equals(original_dataframe)