SELECT day_of_week 
    , day_of_week_num
    , hour_of_day
    , time_of_day
    , COALESCE(borough, 'Unspecified') AS borough
    , complaint_type
    , COUNT(*) AS requests
    , PERCENTILE_APPROX(response_minutes, 0.5) FILTER (WHERE is_response_valid) / 60.0 AS median_response_hours
FROM {{ ref('int_service_requests') }}
WHERE NOT is_midnight_timestamp
GROUP BY 1, 2, 3, 4, 5, 6