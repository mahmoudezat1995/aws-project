

CREATE DATABASE IF NOT EXISTS omniretail_aggregated;

-- Daily sales by region + channel

CREATE EXTERNAL TABLE IF NOT EXISTS omniretail_aggregated.daily_sales_by_region_channel (
    region          string,
    channel         string,
    order_count     bigint,
    gross_revenue   decimal(14,2),
    net_revenue     decimal(14,2),
    units_sold      bigint,
    avg_order_value decimal(12,2)
)
PARTITIONED BY (sale_date string)
STORED AS PARQUET
LOCATION 's3://<AGGREGATED_BUCKET>/daily_sales_by_region_channel/'
TBLPROPERTIES (
    'parquet.compression'           = 'SNAPPY',
    'projection.enabled'            = 'true',
    'projection.sale_date.type'     = 'date',
    'projection.sale_date.range'    = '2026-01-01,NOW',
    'projection.sale_date.format'   = 'yyyy-MM-dd',
    'storage.location.template'     = 's3://<AGGREGATED_BUCKET>/daily_sales_by_region_channel/sale_date=${sale_date}/'
);


-- Top products per day + region
CREATE EXTERNAL TABLE IF NOT EXISTS omniretail_aggregated.top_products_daily (
    region       string,
    sku          string,
    product_name string,
    category     string,
    units_sold   bigint,
    revenue      decimal(14,2)
)
PARTITIONED BY (sale_date string)
STORED AS PARQUET
LOCATION 's3://<AGGREGATED_BUCKET>/top_products_daily/'
TBLPROPERTIES (
    'parquet.compression'           = 'SNAPPY',
    'projection.enabled'            = 'true',
    'projection.sale_date.type'     = 'date',
    'projection.sale_date.range'    = '2026-01-01,NOW',
    'projection.sale_date.format'   = 'yyyy-MM-dd',
    'storage.location.template'     = 's3://<AGGREGATED_BUCKET>/top_products_daily/sale_date=${sale_date}/'
);
