WITH enriched AS (
    SELECT *
    FROM {{ ref('int_service_requests') }}
)
, top_types AS (
    SELECT complaint_type
    FROM enriched
    WHERE created_at >= DATE_SUB(CURRENT_DATE(), 365)
    GROUP BY 1
    ORDER BY COUNT(*) DESC
    LIMIT 15
)
, series AS (
    SELECT complaint_type
    FROM top_types
    UNION ALL 
    SELECT 'ALL TYPES'
)
, bounds AS (
    SELECT MIN(DATE(created_at)) AS first_day
    FROM enriched
)
, calendar AS (
    SELECT EXPLODE(SEQUENCE(first_day, DATE_SUB(CURRENT_DATE(), 1), INTERVAL 1 DAY)) AS ds
    FROM bounds
)
, counts AS (
    SELECT DATE(created_at) AS ds   
        , complaint_type
        , COUNT(*) AS requests
    FROM enriched
    WHERE complaint_type IN (SELECT complaint_type FROM top_types)
    GROUP BY 1, 2 
    UNION ALL 
    SELECT DATE(created_at)
        , 'ALL TYPES'
        , COUNT(*)
    FROM enriched
    GROUP BY 1
)
SELECT c.ds 
    , s.complaint_type
    , COALESCE(n.requests, 0) AS requests
FROM calendar c
CROSS JOIN series s
LEFT JOIN counts n ON n.ds = c.ds 
    AND n.complaint_type = s.complaint_type