{{ config(severity='warn') }}

SELECT unique_key
    , created_at
    , closed_at
FROM {{ ref('int_service_requests') }}
WHERE closed_at < created_at