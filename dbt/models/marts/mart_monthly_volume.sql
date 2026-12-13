SELECT created_month
    , COALESCE(borough, 'UNSPECIFIED') AS borough
    , complaint_type
    , COUNT(*) AS requests
    , PERCENTILE_APPROX(response_minutes, 0.5) FILTER (WHERE is_response_valid) / 60.0  AS median_response_hours
FROM {{ ref('int_service_requests') }}
WHERE created_month < DATE_TRUNC('month', CURRENT_DATE())
GROUP BY 1, 2, 3