CREATE TABLE IF NOT EXISTS raw_files (
    file_id VARCHAR PRIMARY KEY,

    file_kind VARCHAR NOT NULL,

    source_month DATE,

    sha256 VARCHAR NOT NULL,

    storage_ref VARCHAR NOT NULL,

    source_revision VARCHAR,

    CHECK (
        file_kind IN ('complaints', 'targets', 'holidays')
    )
);

CREATE TABLE IF NOT EXISTS run_log (
    run_id UUID PRIMARY KEY,

    file_id VARCHAR REFERENCES raw_files(file_id),

    started_at TIMESTAMPTZ NOT NULL,

    finished_at TIMESTAMPTZ,

    duration_ms BIGINT,

    rows_read BIGINT NOT NULL DEFAULT 0,

    rows_loaded BIGINT NOT NULL DEFAULT 0,

    rows_set_aside BIGINT NOT NULL DEFAULT 0,

    rows_corrected BIGINT NOT NULL DEFAULT 0,

    status VARCHAR NOT NULL DEFAULT 'STARTED',

    error_code VARCHAR,

    input_manifest JSON NOT NULL,

    rules_version VARCHAR NOT NULL,

    code_version VARCHAR NOT NULL,

    CHECK (rows_read >= 0),
    CHECK (rows_loaded >= 0),
    CHECK (rows_set_aside >= 0),
    CHECK (rows_corrected >= 0),
    CHECK (rows_corrected <= rows_loaded),
    CHECK (duration_ms IS NULL OR duration_ms >= 0),

    CHECK (
        status IN (
            'STARTED',
            'SUCCEEDED',
            'SKIPPED_IDENTICAL',
            'FAILED'
        )
    ),

    CHECK (
        status <> 'SUCCEEDED'
        OR (
            finished_at IS NOT NULL
            AND rows_read = rows_loaded + rows_set_aside
        )
    )
);

CREATE TABLE IF NOT EXISTS row_audit (
    run_id UUID NOT NULL REFERENCES run_log(run_id),

    file_id VARCHAR NOT NULL REFERENCES raw_files(file_id),

    row_number BIGINT NOT NULL,

    complaint_key VARCHAR,

    disposition VARCHAR NOT NULL,

    reason_codes VARCHAR[] NOT NULL DEFAULT [],

    correction_codes VARCHAR[] NOT NULL DEFAULT [],

    changed_fields VARCHAR[] NOT NULL DEFAULT [],

    PRIMARY KEY (
        run_id,
        file_id,
        row_number
    ),

    CHECK (row_number > 0),

    CHECK (
        disposition IN ('LOADED', 'SET_ASIDE')
    ),

    CHECK (
        (
            disposition = 'SET_ASIDE'
            AND array_length(reason_codes) > 0
        )
        OR
        (
            disposition = 'LOADED'
            AND array_length(reason_codes) = 0
        )
    )
);

CREATE OR REPLACE VIEW rejects AS

SELECT
    ra.run_id,
    ra.file_id,
    parse_filename(rf.storage_ref) AS source_filename,
    ra.row_number,
    ra.reason_codes,
    rl.finished_at AS rejected_at

FROM row_audit AS ra

INNER JOIN raw_files AS rf
    ON ra.file_id = rf.file_id

INNER JOIN run_log AS rl
    ON ra.run_id = rl.run_id

WHERE ra.disposition = 'SET_ASIDE'
  AND rl.status = 'SUCCEEDED';