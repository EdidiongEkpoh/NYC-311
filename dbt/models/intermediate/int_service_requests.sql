SELECT *    
    , TIMESTAMPDIFF(MINUTE, created_at, closed_at) AS response_minutes
    , closed_at IS NOT NULL AND closed_at >= created_at AS is_response_valid
    , DATE_TRUNC('MONTH', created_at) AS created_month
    , DATE_FORMAT(created_at, 'EEEE') AS day_of_week
    , DAYOFWEEK(created_at) AS day_of_week_num -- 1 = Sunday
    , HOUR(created_at) AS hour_of_day
    , CASE 
            WHEN HOUR(created_at) BETWEEN 5 AND 11 THEN 'Morning'
            WHEN HOUR(created_at) BETWEEN 12 AND 16 THEN 'Afternoon'
            WHEN HOUR(created_at) BETWEEN 17 AND 20 THEN 'Evening'
            ELSE 'Night'
      END AS time_of_day
    , DAYOFWEEK(created_at) IN (1, 7) AS is_weekend
    , DATE_FORMAT(created_at, 'HH:mm:ss') = '00:00:00' AS is_midnight_timestamp
FROM {{ ref('stg_service_requests') }}