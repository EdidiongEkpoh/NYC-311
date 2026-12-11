SELECT borough
    , complaint_type
    , COUNT(*) AS requests
    , AVG(CAST(closed_at IS NOT NULL AS INT)) AS share_closed
    , PERCENTILE_APPROX(response_minutes, 0,5) FILTER (WHERE is_response_valid) / 60.0 AS median_response_hours
    , PERCENTILE_APPROX(response_minutes, 0.9) FILTER (WHERE is_response_valid) / 60.0 AS p90_response_hours
FROM {{ ref('int_service_requests') }}
GROUP BY 1, 2