CREATE OR REFRESH STREAMING TABLE bronze_service_requests (
    CONSTRAINT has_key EXPECT (unique_key IS NOT NULL) ON VIOLATION DROP ROW,
    CONSTRAINT has_updated_at EXPECT (updated_at IS NOT NULL)
)
COMMENT 'Raw NYC 311 service requests from the landing Volume (append-only).'
AS SELECT *
    , _metadata.file_path AS source_file
    , CURRENT_TIMESTAMP() AS ingested_at
FROM STREAM read_files(
    '/Volumes/workspace/nyc311_lake/landing/',
    format => 'json'
);