# OmniRetail — Serverless Data Lake & Analytics Pipeline on AWS

> **AWS Solution Architecture course — Project 7 (Data & Analytics).**
> A fully serverless, three-zone data lake for an omnichannel retailer, from
> real-time ingestion all the way to an executive dashboard — with zero servers
> to manage and cost-control baked into every layer.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![AWS](https://img.shields.io/badge/AWS-Serverless-FF9900)
![IaC](https://img.shields.io/badge/IaC-CloudFormation-527FFF)
![Format](https://img.shields.io/badge/Storage-Parquet%20%7C%20S3-3F8624)

---

## Architecture

![OmniRetail serverless data lake architecture](docs/architecture.png)

*Diagram source: [`docs/architecture.svg`](docs/architecture.svg) (vector), authored in
Lucidchart. A step-by-step narrative is in [`docs/architecture.md`](docs/architecture.md).*

Retail order events (online **and** in-store POS) stream through **Amazon Data
Firehose** — buffered, GZIP-compressed, enriched by a **Lambda** transform, and
dynamically partitioned into the **raw** zone of an **S3** data lake. **AWS Glue**
crawls the raw schema into the **Data Catalog**, then Spark ETL jobs conform it
into columnar **Parquet** in the **curated** zone and roll it into KPI tables in
the **aggregated** zone. **EventBridge Scheduler** orchestrates the Glue
workflow. **Athena** queries every zone with serverless SQL; **Lake Formation**
enforces column- and row-level security; and **QuickSight** serves an executive
dashboard from **SPICE** with per-region row-level security. **IAM + KMS** secure
everything end to end.

---

## Business scenario

**OmniRetail Co.** sells across two channels — an e-commerce storefront and
in-store point-of-sale terminals across four regions (US-WEST, US-EAST,
EU-CENTRAL, APAC). Leadership needs a near-real-time view of trading:

- **Revenue**, **order count**, **average order value (AOV)**, and **units sold**
- **Sales by region and channel** (online vs in-store)
- **Top-selling products** and categories
- All while keeping **customer PII** protected and giving **regional managers**
  visibility into **only their own region**.

This project delivers exactly that as a serverless data platform.

---

## Three-zone data lake

| Zone | Format | Partitioning | Purpose |
|---|---|---|---|
| **Raw** | GZIP JSON | `ingest_date` | Immutable landing zone — exactly as ingested |
| **Curated** | Snappy Parquet | `year/month/day/region` | Cleaned, typed, deduped, columnar |
| **Aggregated** | Snappy Parquet | `sale_date` | Small pre-computed KPI tables for dashboards |

Data quality and query efficiency improve as data flows "downhill". Full schemas
are in the [data dictionary](docs/data-dictionary.md).

---

## Repository structure

```
.
├── README.md                     ← you are here
├── docs/
│   ├── architecture.png / .svg   ← the architecture diagram (embedded above)
│   ├── dashboard.png             ← executive dashboard (live Athena data)
│   ├── architecture.md           ← narrative walkthrough & data flow
│   ├── data-dictionary.md        ← raw / curated / aggregated schemas
│   ├── cost-estimate.md          ← monthly cost + cost-control levers
│   ├── security-governance.md    ← IAM / KMS / Lake Formation design
│   └── deployment-runbook.md     ← optional step-by-step deploy + teardown
├── infrastructure/cloudformation/ ← 6 modular IaC stacks (see below)
├── glue/                          ← PySpark ETL jobs (curate, aggregate)
├── ingestion/                     ← data generator, Firehose transform Lambda
├── athena/                        ← DDL (partition projection) + KPI queries
├── quicksight/                    ← executive dashboard design + RLS mapping
└── data/sample/                   ← generated sample transaction events
```

The CloudFormation stacks deploy in order:

| Stack | Creates |
|---|---|
| `01-storage-kms.yaml` | KMS CMK + 3 zone buckets (SSE-KMS, versioning, Intelligent-Tiering, lifecycle) |
| `02-ingestion.yaml` | Firehose delivery stream + transform Lambda + delivery role |
| `03-glue-catalog-etl.yaml` | Glue databases, raw crawler, 2 Spark jobs, workflow |
| `04-athena.yaml` | Athena results bucket + workgroup (encryption + scan guardrail) |
| `05-orchestration.yaml` | EventBridge Scheduler → `glue:StartWorkflowRun` |
| `06-lakeformation.yaml` | Lake Formation registration + column/row security |



---

## Querying & cost control (Athena)

Athena bills **per TB scanned**, so the design minimizes bytes read:

- **Partition projection** on every table — no crawler needed just to query, and
  filters on `year/month/day/region` prune to only the relevant files.
- **Columnar Parquet + Snappy** — reads only the needed columns/row-groups.
- **Aggregated zone** — dashboards hit pre-rolled KB-sized tables, not raw events.
- **Workgroup guardrail** — a per-query bytes-scanned ceiling stops runaway scans.

Example queries live in [`athena/queries/`](athena/queries/); each is annotated
with the cost lesson it demonstrates. See the full breakdown in
[cost-estimate.md](docs/cost-estimate.md).

---

## Security & governance

- **Encryption** — one KMS CMK (rotation on) encrypts all zones + Athena results
  with SSE-KMS; bucket policies enforce TLS in transit.
- **Least privilege** — a scoped IAM role per component (Firehose, Lambda, Glue,
  Scheduler, analysts, managers).
- **Column-level security** — Lake Formation masks PII (`customer_email`,
  `card_token`) from analysts.
- **Row-level security** — a Lake Formation data-cells filter limits regional
  managers to their region; QuickSight RLS enforces the same at the dashboard.

Details in [security-governance.md](docs/security-governance.md) and the
[QuickSight design](quicksight/dashboard-design.md).

---

## Deployment & live validation

This project was **deployed end-to-end to AWS and validated with real data** — not
just designed. All applicable CloudFormation stacks were provisioned in `us-east-1`,
**3,000 synthetic orders** were processed through the pipeline, and every figure
below comes straight from **live Amazon Athena queries**.

### Executive dashboard (rendered from live Athena results)

![OmniRetail executive dashboard](docs/dashboard.png)

*Built from the `omniretail_aggregated` tables the Glue jobs produced — the same data
an Amazon QuickSight dashboard would consume. See
[`quicksight/dashboard-design.md`](quicksight/dashboard-design.md) for the QuickSight
design (SPICE in-memory caching + row-level security).*

### Live pipeline results

| KPI | Value |
|---|---|
| Orders processed | 3,000 |
| Net revenue | **$608,935.48** |
| Units sold | 6,456 |
| Average order value | $219.22 |
| Data scanned per query | **~9–18 KB** (partition pruning + columnar Parquet) |

### Lake Formation fine-grained security — verified live

The **same** query run by two principals proves column + row security is enforced at
the lake:

| `SELECT count(*) … GROUP BY region` | Admin (data-lake admin) | Region-manager role |
|---|---|---|
| US-WEST | 793 | **793** |
| US-EAST | 725 | *hidden* |
| EU-CENTRAL | 727 | *hidden* |
| APAC | 755 | *hidden* |

The manager role also could **not** see the `customer_email` or `card_token` columns
(masked), while the admin could — column-level security working alongside the row filter.

### Note on ingestion & BI on a free-tier account

AWS's **new Free plan** (accounts created after 15 Jul 2025) restricts services with no
free-tier allowance — which includes **Amazon Data Firehose** and **Amazon QuickSight**.
Both are fully implemented in this repo (Firehose in
[`02-ingestion.yaml`](infrastructure/cloudformation/02-ingestion.yaml) + the
[transform Lambda](ingestion/firehose_transform_lambda.py); QuickSight in
[`quicksight/dashboard-design.md`](quicksight/dashboard-design.md)). For this live run,
records were loaded **directly into the S3 raw zone** — which the crawler, ETL, Athena,
and Lake Formation process **identically** — and the dashboard above is rendered from the
resulting aggregated data. On a Paid-plan account, deploying stack `02` enables real
Firehose streaming with no other changes.

---

## How this maps to the project brief

### Key AWS services

| Service | Where it lives in this repo |
|---|---|
| **S3** (raw/curated/aggregated, Intelligent-Tiering, lifecycle) | `infrastructure/cloudformation/01-storage-kms.yaml` |
| **Amazon Data Firehose** (formerly Kinesis Data Firehose — buffering, compression, inline transform) | `02-ingestion.yaml`, `ingestion/firehose_transform_lambda.py` |
| **AWS Glue** (crawler, Spark ETL, Data Catalog) | `03-glue-catalog-etl.yaml`, `glue/*.py` |
| **Amazon Athena** (serverless SQL, partitioning) | `04-athena.yaml`, `athena/` |
| **AWS Lake Formation** (column + row governance) | `06-lakeformation.yaml`, `docs/security-governance.md` |
| **Amazon QuickSight** (SPICE, RLS) | `quicksight/dashboard-design.md` |
| **EventBridge Scheduler** (orchestration) | `05-orchestration.yaml` |
| **IAM + KMS** (encryption, access policies) | across all stacks; `docs/security-governance.md` |

### Learning outcomes

| Learning outcome | Delivered by |
|---|---|
| Design a three-zone (raw/curated/aggregated) S3 data lake | Storage stack + [data dictionary](docs/data-dictionary.md) |
| Ingest streaming data via Firehose with inline transformation | Ingestion stack + transform Lambda |
| Use Glue crawlers & ETL to convert JSON → partitioned Parquet | Glue stack + `glue/curate_transactions.py` |
| Write Athena SQL with partition filters to minimize scan cost | `athena/queries/` (annotated) |
| Apply Lake Formation column- and row-level governance | Lake Formation stack |
| Build QuickSight dashboards on Athena with SPICE caching | `quicksight/dashboard-design.md` |

---

## Cleanup

Deleting the CloudFormation stacks in reverse order removes all managed
resources; the buckets use `DeletionPolicy: Retain` so data is never destroyed by
accident. See the [teardown section](docs/deployment-runbook.md#teardown).

## Future enhancements

- Swap Firehose→Glue for **Kinesis Data Streams + managed Flink** for sub-second latency.
- Add **data quality checks** (Glue Data Quality / Great Expectations) in the curate step.
- Add **Iceberg** table format for ACID upserts and time travel on the curated zone.
- Wire **CI/CD** (`cfn-lint` + `aws cloudformation deploy`) via GitHub Actions.

## License

[MIT](LICENSE)
