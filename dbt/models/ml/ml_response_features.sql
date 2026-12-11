WITH now_ny AS (
    SELECT FROM_UTC_TIMESTAMP(CURRENT_TIMESTAMP(), 'America/New_York') AS ts
)
SELECT unique_key
    , created_at
    , borough
    , agency
    , complaint_type
    , descriptor
    , location_type
    , channel
    , hour_of_day
    , day_of_week_num
    , MONTH(created_at) AS month_of_year
    , is_weekend
    , is_midnight_timestamp
    , GREATEST(1.0 / 60,
        CASE WHEN closed_at IS NOT NULL THEN response_minutes / 60.0
        ELSE TIMESTAMPDIFF(MINUTE, created_at, (SELECT ts FROM now_ny)) / 60.0 END) AS duration_hours
    , closed_at IS NOT NULL AS event_observed
FROM  {{ ref('int_service_requests') }}
WHERE borough IS NOT NULL 
    AND (closed_at IS NULL OR closed_at >= created_at)