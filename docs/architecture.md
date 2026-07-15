# Architecture Walkthrough

This document narrates the end-to-end data flow. See the diagram in
[`architecture.png`](architecture.png) (embedded in the [README](../README.md)).

## Design principles

1. **Fully serverless** — no clusters or servers to manage; every component scales
   to zero and bills per use (Firehose per GB, Glue per DPU-hour, Athena per TB
   scanned, QuickSight per user/SPICE).
2. **Three-zone lake** — raw / curated / aggregated, each with its own bucket,
   format, and lifecycle. Data quality and query performance improve as data
   flows "downhill".
3. **Schema-on-read → schema-on-write** — raw JSON is flexible; curated Parquet is
   typed, partitioned and columnar for cheap analytics.
4. **Governance at the lake, not the app** — Lake Formation enforces column/row
   security centrally so every consumer (Athena, QuickSight) inherits it.
5. **Cost control by design** — columnar Parquet + partition pruning + SPICE
   caching keep per-query and per-dashboard costs near zero.

## The nine stages

| # | Stage | Service | What happens |
|---|---|---|---|
| 1 | **Sources** | (simulated) | POS + e-commerce checkout emit order-event JSON. `ingestion/data_generator.py` reproduces this. |
| 2 | **Ingestion** | Amazon Data Firehose | Buffers (128 MB / 60 s), invokes the transform Lambda, GZIP-compresses, dynamically partitions by `ingest_date`, delivers to the **raw** bucket (bad records → error prefix). |
| 3 | **Raw zone** | S3 | Immutable landing zone: GZIP JSON, versioned, KMS-encrypted, lifecycle → Glacier IR after 90 days, expire after 365. |
| 4a | **Schema discovery** | Glue Crawler | Infers the raw schema, registers `omniretail_raw.transactions` in the Data Catalog. |
| 4b | **Curate ETL** | Glue Spark job | Reads raw JSON, cleans/casts/dedupes, explodes line items, writes **curated** Snappy Parquet partitioned by `year/month/day/region`. |
| 4c | **Aggregate ETL** | Glue Spark job | Rolls curated data into small KPI tables in the **aggregated** zone. |
| 5 | **Orchestration** | EventBridge Scheduler | On a schedule, starts the Glue **Workflow**: crawler → curate → aggregate. |
| 6 | **Query** | Athena | Serverless SQL over all zones; a workgroup enforces result location, encryption and a per-query scan ceiling. |
| 7 | **Governance** | Lake Formation | Registers the curated location; column masking (PII) + row filters (region) applied to every query. |
| 8 | **Visualization** | QuickSight | Athena dataset imported into SPICE; executive dashboard with row-level security by region. |
| 9 | **Security** | IAM + KMS | One CMK encrypts every zone at rest; least-privilege roles per component. |

## Why two curated tables?

`transactions` (order grain) answers "how many orders, what revenue, what AOV";
`order_items` (line grain, exploded from the `items[]` array) answers "which
products / categories sell". Splitting them keeps each query scanning only the
grain it needs.

## Failure handling

- **Bad ingest records** — the transform Lambda marks unparseable events
  `ProcessingFailed`; Firehose routes them to `raw/_errors/…` for inspection
  without blocking the batch.
- **Re-delivered events** — Firehose has at-least-once semantics, so the curate
  job de-duplicates on `order_id`.
- **Empty runs** — the curate job exits cleanly (with `job.commit()`) when Glue
  job bookmarks find no new objects.
