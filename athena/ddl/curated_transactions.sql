

CREATE DATABASE IF NOT EXISTS omniretail_curated;

-- Order grain
CREATE EXTERNAL TABLE IF NOT EXISTS omniretail_curated.transactions (
    order_id        string,
    transaction_ts  timestamp,
    channel         string,
    store_id        string,
    customer_id     string,
    customer_email  string,        -- PII: masked via Lake Formation column security
    loyalty_tier    string,
    payment_method  string,
    card_token      string,        -- PII: masked via Lake Formation column security
    currency        string,
    item_count      int,
    subtotal        decimal(12,2),
    discount_amount decimal(12,2),
    tax_amount      decimal(12,2),
    net_revenue     decimal(12,2),
    order_total     decimal(12,2)
)
PARTITIONED BY (year string, month string, day string, region string)
STORED AS PARQUET
LOCATION 's3://<CURATED_BUCKET>/transactions/'
TBLPROPERTIES (
    'parquet.compression'          = 'SNAPPY',
    'projection.enabled'           = 'true',
    'projection.year.type'         = 'integer',
    'projection.year.range'        = '2026,2030',
    'projection.month.type'        = 'integer',
    'projection.month.range'       = '1,12',
    'projection.month.digits'      = '2',
    'projection.day.type'          = 'integer',
    'projection.day.range'         = '1,31',
    'projection.day.digits'        = '2',
    'projection.region.type'       = 'enum',
    'projection.region.values'     = 'US-WEST,US-EAST,EU-CENTRAL,APAC',
    'storage.location.template'    = 's3://<CURATED_BUCKET>/transactions/year=${year}/month=${month}/day=${day}/region=${region}/'
);


-- Line-item grain
CREATE EXTERNAL TABLE IF NOT EXISTS omniretail_curated.order_items (
    order_id       string,
    transaction_ts timestamp,
    channel        string,
    sku            string,
    product_name   string,
    category       string,
    quantity       int,
    unit_price     decimal(12,2),
    line_revenue   decimal(12,2)
)
PARTITIONED BY (year string, month string, day string, region string)
STORED AS PARQUET
LOCATION 's3://<CURATED_BUCKET>/order_items/'
TBLPROPERTIES (
    'parquet.compression'          = 'SNAPPY',
    'projection.enabled'           = 'true',
    'projection.year.type'         = 'integer',
    'projection.year.range'        = '2026,2030',
    'projection.month.type'        = 'integer',
    'projection.month.range'       = '1,12',
    'projection.month.digits'      = '2',
    'projection.day.type'          = 'integer',
    'projection.day.range'         = '1,31',
    'projection.day.digits'        = '2',
    'projection.region.type'       = 'enum',
    'projection.region.values'     = 'US-WEST,US-EAST,EU-CENTRAL,APAC',
    'storage.location.template'    = 's3://<CURATED_BUCKET>/order_items/year=${year}/month=${month}/day=${day}/region=${region}/'
);
