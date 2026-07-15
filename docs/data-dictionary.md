# Data Dictionary

Schemas for every zone of the OmniRetail data lake. Field names match the
[data generator](../ingestion/data_generator.py), the [Glue jobs](../glue/) and
the [Athena DDL](../athena/ddl/).

---

## Raw zone — `omniretail_raw.transactions`

Newline-delimited JSON, GZIP-compressed, delivered by Amazon Data Firehose.
Partitioned by `ingest_date` (delivery/processing date).

| Field | Type | Notes |
|---|---|---|
| `order_id` | string (UUID) | Unique per order |
| `transaction_ts` | string (ISO-8601) | Event time, UTC (`...Z`) |
| `channel` | string | `ONLINE` or `IN_STORE` |
| `store_id` | string \| null | `STORE-###` for in-store, null for online |
| `region` | string | `US-WEST`, `US-EAST`, `EU-CENTRAL`, `APAC` |
| `customer` | struct | `{customer_id, email, loyalty_tier}` |
| `customer.email` | string | **PII** — masked downstream |
| `payment` | struct | `{method, card_token}` |
| `payment.card_token` | string \| null | **PII** — masked downstream |
| `currency` | string | `USD`, `EUR`, `SGD` (by region) |
| `items` | array&lt;struct&gt; | `{sku, product_name, category, quantity, unit_price, line_revenue}` |
| `item_count` | int | Number of line items |
| `subtotal` | double | Sum of line revenue before discount |
| `discount_amount` | double | Promo/loyalty discount |
| `tax_amount` | double | Tax on the discounted subtotal |
| `net_revenue` | double | Revenue excl. tax (subtotal − discount) |
| `order_total` | double | Amount charged (net + tax) |
| `ingest_ts` | string | Added by the Firehose transform Lambda |
| `ingest_date` | string (partition) | `YYYY-MM-DD`, dynamic-partition key |

---

## Curated zone (Snappy Parquet, partitioned by `year/month/day/region`)

### `omniretail_curated.transactions` — order grain (one row per order)

| Field | Type | Notes |
|---|---|---|
| `order_id` | string | |
| `transaction_ts` | timestamp | Cast from raw string |
| `channel` | string | |
| `store_id` | string | |
| `customer_id` | string | Flattened from `customer` |
| `customer_email` | string | **PII** — excluded by Lake Formation column security |
| `loyalty_tier` | string | |
| `payment_method` | string | |
| `card_token` | string | **PII** — excluded by Lake Formation column security |
| `currency` | string | |
| `item_count` | int | |
| `subtotal` | decimal(12,2) | |
| `discount_amount` | decimal(12,2) | |
| `tax_amount` | decimal(12,2) | |
| `net_revenue` | decimal(12,2) | |
| `order_total` | decimal(12,2) | |
| `year`,`month`,`day`,`region` | string (partitions) | |

### `omniretail_curated.order_items` — line grain (one row per item)

| Field | Type | Notes |
|---|---|---|
| `order_id` | string | Foreign key to `transactions` |
| `transaction_ts` | timestamp | |
| `channel` | string | |
| `sku` | string | |
| `product_name` | string | |
| `category` | string | |
| `quantity` | int | |
| `unit_price` | decimal(12,2) | |
| `line_revenue` | decimal(12,2) | `unit_price × quantity` |
| `year`,`month`,`day`,`region` | string (partitions) | |

---

## Aggregated zone (Snappy Parquet, partitioned by `sale_date`)

### `omniretail_aggregated.daily_sales_by_region_channel`

| Field | Type | Notes |
|---|---|---|
| `region` | string | |
| `channel` | string | |
| `order_count` | bigint | Distinct orders |
| `gross_revenue` | decimal(14,2) | Sum of `order_total` |
| `net_revenue` | decimal(14,2) | Sum of `net_revenue` |
| `units_sold` | bigint | Sum of `item_count` |
| `avg_order_value` | decimal(12,2) | AOV |
| `sale_date` | string (partition) | `YYYY-MM-DD` |

### `omniretail_aggregated.top_products_daily`

| Field | Type | Notes |
|---|---|---|
| `region` | string | |
| `sku` | string | |
| `product_name` | string | |
| `category` | string | |
| `units_sold` | bigint | Sum of `quantity` |
| `revenue` | decimal(14,2) | Sum of `line_revenue` |
| `sale_date` | string (partition) | `YYYY-MM-DD` |
