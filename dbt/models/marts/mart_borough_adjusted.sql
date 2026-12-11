WITH base AS (
    SELECT borough
        , complaint_type
        , response_minutes
    FROM {{ ref('int_service_requests') }}
    WHERE is_response_valid AND borough IS NOT NULL
)
, city AS (
    SELECT complaint_type
        , PERCENTILE_APPROX(response_minutes, 0.5) AS city_median
    FROM base
    GROUP BY 1
)
, borough AS (
    SELECT borough
        , complaint_type
        , COUNT(*) AS n 
        , PERCENTILE_APPROX(response_minutes, 0.5) AS borough_median
    FROM base
    GROUP BY 1, 2
)
SELECT b.borough
    , SUM(b.n) AS requests_compared
    , COUNT(DISTINCT b.complaint_type) AS complaint_types_compared
    , SUM(b.n * b.borough_median / c.city_median) / SUM(b.n) AS response_index
FROM borough b
JOIN city c ON c.complaint_type = b.complaint_type
WHERE c.city_median > 0
    AND b.n >= 30 
GROUP BY 1