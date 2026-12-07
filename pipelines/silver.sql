CREATE OR REFRESH STREAMING TABLE silver_service_requests
COMMENT 'Current state of every NYC 311 service request';
CREATE FLOW silver_service_requests_cdc AS AUTO CDC INTO silver_service_requests
FROM STREAM(bronze_service_requests)
KEYS (unique_key)
SEQUENCE BY updated_at
STORED AS SCD TYPE 1;