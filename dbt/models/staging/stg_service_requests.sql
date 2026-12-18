SELECT CAST(unique_key AS STRING) AS unique_key
    , TRY_CAST(created_date AS TIMESTAMP) AS created_at
    , TRY_CAST(closed_date AS TIMESTAMP) AS closed_at
    , TRY_CAST(resolution_action_updated_date AS TIMESTAMP) AS resolution_updated_at
    , TRY_CAST(updated_at AS TIMESTAMP) AS source_updated_at
    , UPPER(TRIM(agency)) AS agency
    , agency_name
    , UPPER(TRIM(complaint_type)) AS complaint_type
    , descriptor
    , location_type
    , incident_zip
    , NULLIF(UPPER(TRIM(borough)), 'UNSPECIFIED') AS borough
    , status
    , community_board
    , open_data_channel_type AS channel
    , TRY_CAST(latitude AS DOUBLE) AS latitude
    , TRY_CAST(longitude AS DOUBLE) AS longitude
    , ingested_at
FROM {{ source('nyc311_lake', 'silver_service_requests') }}
