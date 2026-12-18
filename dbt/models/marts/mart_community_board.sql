

SELECT community_board
    , UPPER(TRIM(SUBSTRING(community_board, 4))) AS borough
    , COUNT(*) AS requests
    , PERCENTILE_APPROX(response_minutes, 0.5) FILTER (WHERE is_response_valid) / 60.0 AS median_response_hours
FROM {{ ref('int_service_requests') }}
WHERE TRY_CAST(SUBSTRING(community_board, 1, 2) AS INT) BETWEEN 1 AND 18
GROUP BY 1, 2