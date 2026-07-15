# Cost Estimate & Cost-Control Levers

Illustrative **us-east-1** pricing for a small retail workload. Real costs depend
on volume — the point of this project is that a fully serverless design costs
almost nothing at rest and scales linearly with use.

## Assumptions

- ~1 million order events/month (~1 KB each raw) ≈ **1 GB/month raw** ingest.
- Curated Parquet compresses to a fraction of the raw JSON.
- Analysts run ~500 Athena queries/month, mostly against the aggregated zone.
- 5 QuickSight authors/readers on the executive dashboard.

## Monthly estimate

| Service | Driver | Est. cost |
|---|---|---|
| **Amazon Data Firehose** | ~1 GB ingested ($0.029/GB, first tier) | **< $1** |
| **Lambda (transform)** | ~1 M invocations, 256 MB, <100 ms | **< $1** |
| **S3 storage** | few GB across 3 zones + Intelligent-Tiering | **~$1–3** |
| **Glue crawler + 2 Spark jobs** | ~hourly, 2× G.1X, minutes each (~$0.44/DPU-hr) | **~$15–40** |
| **Athena** | $5/TB scanned; partition-pruned + aggregated ⇒ MB-scale scans | **< $2** |
| **QuickSight** | 1 author ($24) + readers/SPICE | **~$24–50** |
| **KMS** | 1 CMK ($1) + requests | **~$1–2** |
| **EventBridge Scheduler** | 14 M free invocations/month | **$0** |
| | **Estimated total** | **≈ $45–95 / month** |

> Glue and QuickSight dominate. In a course/demo you can run the workflow
> **on-demand** instead of hourly and use QuickSight's free trial to push this
> well under $10.

## Cost-control levers (the graded learning outcome)

1. **Partition pruning** — always filter on `year/month/day` (and `region`).
   A query that scans one day instead of a year cuts Athena cost ~365×.
2. **Columnar Parquet + Snappy** — Athena reads only the columns/row-groups it
   needs; typically 10–30× less scanned than raw JSON.
3. **Aggregated zone** — dashboards read pre-rolled tables (KB), not raw events.
4. **SPICE caching** — QuickSight serves the dashboard from memory, so opening it
   does **not** re-query Athena each time.
5. **Workgroup guardrail** — `BytesScannedCutoffPerQuery` (default 10 GiB) kills
   runaway queries before they run up a bill.
6. **Athena query-result reuse** — repeated identical queries return cached
   results at no scan cost.
7. **Lifecycle + Intelligent-Tiering** — cold raw data moves to Glacier IR /
   archive tiers automatically.
8. **Firehose buffering & GZIP** — fewer, compressed S3 objects reduce request
   and storage costs and avoid the small-files problem.
