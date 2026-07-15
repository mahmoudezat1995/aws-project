# Deployment Runbook (optional)

Step-by-step guide to deploy the OmniRetail data lake into an AWS account and
tear it down. **This is optional** — the required deliverables are the diagram
and documentation. Deploying incurs cost (see [cost-estimate.md](cost-estimate.md)).

> All commands assume the AWS CLI v2 is configured (`aws configure`) with an
> admin-ish role, and a shell in the repo root. Set your project prefix/region:
>
> ```bash
> export PROJECT=omniretail
> export REGION=us-east-1
> export ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
> ```

## Prerequisites

- AWS CLI v2, credentials with rights to create S3/KMS/IAM/Glue/Firehose/Lambda/
  Athena/Lake Formation resources.
- Python 3.10+ (`boto3` only needed to stream data: `pip install boto3`).
- A QuickSight subscription (for the dashboard step).

## 1. Storage & encryption

```bash
aws cloudformation deploy \
  --template-file infrastructure/cloudformation/01-storage-kms.yaml \
  --stack-name $PROJECT-01-storage \
  --parameter-overrides ProjectName=$PROJECT \
  --region $REGION
```

## 2. Upload Glue scripts to a scripts bucket

```bash
export SCRIPTS_BUCKET=$PROJECT-glue-scripts-$ACCOUNT-$REGION
aws s3 mb s3://$SCRIPTS_BUCKET --region $REGION
aws s3 cp glue/curate_transactions.py  s3://$SCRIPTS_BUCKET/scripts/glue/
aws s3 cp glue/aggregate_kpis.py       s3://$SCRIPTS_BUCKET/scripts/glue/
```

## 3. Ingestion (Firehose + transform Lambda)

```bash
aws cloudformation deploy \
  --template-file infrastructure/cloudformation/02-ingestion.yaml \
  --stack-name $PROJECT-02-ingestion \
  --parameter-overrides ProjectName=$PROJECT \
  --capabilities CAPABILITY_NAMED_IAM --region $REGION
```

## 4. Glue catalog, ETL jobs & workflow

```bash
aws cloudformation deploy \
  --template-file infrastructure/cloudformation/03-glue-catalog-etl.yaml \
  --stack-name $PROJECT-03-glue \
  --parameter-overrides ProjectName=$PROJECT GlueScriptsBucket=$SCRIPTS_BUCKET \
  --capabilities CAPABILITY_NAMED_IAM --region $REGION
```

## 5. Athena workgroup

```bash
aws cloudformation deploy \
  --template-file infrastructure/cloudformation/04-athena.yaml \
  --stack-name $PROJECT-04-athena \
  --parameter-overrides ProjectName=$PROJECT --region $REGION
```

## 6. Orchestration (EventBridge Scheduler)

```bash
aws cloudformation deploy \
  --template-file infrastructure/cloudformation/05-orchestration.yaml \
  --stack-name $PROJECT-05-orchestration \
  --parameter-overrides ProjectName=$PROJECT ScheduleExpression="rate(1 hour)" \
  --capabilities CAPABILITY_NAMED_IAM --region $REGION
```

## 7. Generate & stream sample data

```bash
python ingestion/data_generator.py --stream $PROJECT-raw-ingestion --records 5000
```

Wait ~1–2 minutes for Firehose to flush, then confirm objects landed:

```bash
aws s3 ls s3://$PROJECT-datalake-raw-$ACCOUNT-$REGION/raw/transactions/ --recursive | head
```

## 8. Run the pipeline

Start the Glue workflow once (or wait for the schedule):

```bash
aws glue start-workflow-run --name $PROJECT-pipeline --region $REGION
```

The workflow runs: raw crawler → curate job → aggregate job. Watch it in the
Glue console (Workflows), or poll `aws glue get-workflow-run`.

## 9. Query in Athena

In the Athena console, select the `omniretail-analytics` workgroup, then run the
DDL to register curated/aggregated tables (partition projection means no crawler
needed to query them):

- `athena/ddl/curated_transactions.sql`  *(replace `<CURATED_BUCKET>`)*
- `athena/ddl/aggregated_kpis.sql`        *(replace `<AGGREGATED_BUCKET>`)*

Then run the sample queries in `athena/queries/`.

## 10. Governance (Lake Formation) — optional

```bash
aws cloudformation deploy \
  --template-file infrastructure/cloudformation/06-lakeformation.yaml \
  --stack-name $PROJECT-06-lakeformation \
  --parameter-overrides ProjectName=$PROJECT \
    DataLakeAdminArn=arn:aws:iam::$ACCOUNT:role/<admin-role> \
    AnalystRoleArn=arn:aws:iam::$ACCOUNT:role/<analyst-role> \
    RegionManagerRoleArn=arn:aws:iam::$ACCOUNT:role/<manager-role> \
    ManagerRegion=US-WEST \
  --capabilities CAPABILITY_NAMED_IAM --region $REGION
```

> Note: register Lake Formation before relying on grants, and add yourself as a
> data-lake admin so you don't lock yourself out of the catalog.

## 11. QuickSight dashboard

Follow [`quicksight/dashboard-design.md`](../quicksight/dashboard-design.md):
grant QuickSight access to Athena + the buckets/KMS key, create an Athena dataset
on the aggregated tables, import to **SPICE**, build the visuals, and configure
**row-level security**.

## Teardown

Delete stacks in reverse order. Buckets are `Retain`, so empty and delete them
last if you want the data gone.

```bash
for s in 06-lakeformation 05-orchestration 04-athena 03-glue 02-ingestion 01-storage; do
  aws cloudformation delete-stack --stack-name $PROJECT-$s --region $REGION
  aws cloudformation wait stack-delete-complete --stack-name $PROJECT-$s --region $REGION
done
# Then, if desired, empty + remove the retained buckets and the scripts bucket.
```
