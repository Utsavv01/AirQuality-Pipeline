CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id         SERIAL PRIMARY KEY,
    source_file    TEXT        NOT NULL,
    started_at     TIMESTAMPTZ NOT NULL,
    finished_at    TIMESTAMPTZ,
    rows_read      INT,
    rows_loaded    INT,
    rows_rejected  INT,
    status         TEXT
);