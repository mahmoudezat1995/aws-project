
CREATE DATABASE IF NOT EXISTS omniretail_raw;

CREATE EXTERNAL TABLE IF NOT EXISTS omniretail_raw.transactions (
    order_id        string,
    transaction_ts  string,
    channel         string,
    store_id        string,
    region          string,
    customer        struct<customer_id:string, email:string, loyalty_tier:string>,
    payment         struct<method:string, card_token:string>,
    currency        string,
    items           array<struct<
                        sku:string,
                        product_name:string,
                        category:string,
                        quantity:int,
                        unit_price:double,
                        line_revenue:double
                    >>,
    item_count      int,
    subtotal        double,
    discount_amount double,
    tax_amount      double,
    net_revenue     double,
    order_total     double,
    ingest_ts       string
)
PARTITIONED BY (ingest_date string)
ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe'
WITH SERDEPROPERTIES ('ignore.malformed.json' = 'true')
LOCATION 's3://<RAW_BUCKET>/raw/transactions/'
TBLPROPERTIES (
    'projection.enabled'          = 'true',
    'projection.ingest_date.type' = 'date',
    'projection.ingest_date.range'  = '2026-01-01,NOW',
    'projection.ingest_date.format' = 'yyyy-MM-dd',
    'storage.location.template'   = 's3://<RAW_BUCKET>/raw/transactions/ingest_date=${ingest_date}/'
);

