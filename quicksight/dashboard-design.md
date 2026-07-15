# QuickSight Executive Dashboard — Design

An executive KPI dashboard for OmniRetail leadership, powered by Athena over the
**aggregated** zone and cached in **SPICE** for fast, low-cost rendering.

## Data sources & datasets

| Dataset | Source table | Import mode |
|---|---|---|
| `daily_sales` | `omniretail_aggregated.daily_sales_by_region_channel` | **SPICE** |
| `top_products` | `omniretail_aggregated.top_products_daily` | **SPICE** |

Both connect through the **Athena data source** using the
`omniretail-analytics` workgroup. Because the aggregated tables are tiny,
importing them into SPICE is cheap and refreshes in seconds (schedule daily, or
after the Glue workflow finishes).

## Prerequisites (one-time)

1. In *Manage QuickSight → Security & permissions*, grant QuickSight access to
   **Athena**, the **aggregated** + **athena-results** S3 buckets, and the **KMS
   key**.
2. Create the Athena data source, then the two datasets above; set import to
   **SPICE**; add a daily refresh schedule.

## Dashboard layout

**Header — KPI cards (from `daily_sales`)**

| Card | Metric |
|---|---|
| Net Revenue | `sum(net_revenue)` |
| Orders | `sum(order_count)` |
| Avg Order Value | `sum(gross_revenue) / sum(order_count)` |
| Units Sold | `sum(units_sold)` |

**Row 1**
- **Revenue trend** — line chart: `sale_date` (x) × `sum(net_revenue)` (y),
  colored by `channel` (Online vs In-Store).
- **Revenue by region** — bar chart: `region` × `sum(net_revenue)`.

**Row 2**
- **Channel mix** — donut: `channel` share of `net_revenue`.
- **Top 10 products** — horizontal bar (from `top_products`): `product_name` ×
  `sum(revenue)`, sorted desc, limited to 10.

**Controls**
- Date-range filter on `sale_date`.
- Region and channel dropdown filters (parameter-driven).

## Row-level security (RLS)

Enforce per-region visibility at the dashboard layer, complementing Lake
Formation. Create a **permissions dataset** mapping QuickSight users to regions:

| UserName | region |
|---|---|
| `alice@omniretail.co` | US-WEST |
| `omar@omniretail.co` | EU-CENTRAL |
| `exec@omniretail.co` | *(blank = all regions)* |

Apply it to both datasets (*Row-level security → the permissions dataset*). A
blank `region` grants all-region access (executives); a specific value restricts
that user to their region. Leaving a user out of the table denies all rows.

## Why SPICE here

- **Speed** — in-memory rendering; opening the dashboard doesn't re-hit Athena.
- **Cost** — no Athena scan per view; combined with the aggregated zone the
  dashboard is effectively free to browse.
- **Concurrency** — SPICE absorbs many simultaneous viewers without load on the
  lake.

