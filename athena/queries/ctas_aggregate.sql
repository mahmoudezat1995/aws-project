CREATE TABLE omniretail_aggregated.daily_sales_by_region_channel_ctas
WITH (
    format            = 'PARQUET',
    parquet_compression = 'SNAPPY',
    partitioned_by    = ARRAY['sale_date'],
    external_location = 's3://<AGGREGATED_BUCKET>/daily_sales_by_region_channel_ctas/'
) AS
SELECT
    region,
    channel,
    count(DISTINCT order_id)              AS order_count,
    sum(order_total)                      AS gross_revenue,
    sum(net_revenue)                      AS net_revenue,
    sum(item_count)                       AS units_sold,
    round(avg(order_total), 2)            AS avg_order_value,
    cast(date(transaction_ts) AS varchar) AS sale_date
FROM omniretail_curated.transactions
WHERE year = '2026' AND month = '07'
GROUP BY region, channel, cast(date(transaction_ts) AS varchar);
