# Security & Governance

Defense in depth across encryption, identity, and fine-grained data access.

## Encryption at rest (KMS)

- A single customer-managed **KMS CMK** (`alias/omniretail-datalake`, key rotation
  enabled) encrypts **all three zones** plus the Athena results bucket, using
  SSE-KMS with **S3 Bucket Keys** enabled to cut KMS request costs.
- Firehose encrypts delivered objects with the same CMK; Glue reads/writes with
  `kms:Decrypt` / `kms:GenerateDataKey` granted to its role.
- The key policy grants the account root (so IAM policies can delegate) and the
  `firehose`, `glue`, and `s3` service principals the minimum key actions.

## Encryption in transit

- Every zone bucket policy **denies requests where `aws:SecureTransport = false`**,
  forcing TLS.

## Identity & least privilege (IAM roles)

| Role | Used by | Scope |
|---|---|---|
| `omniretail-firehose-transform-role` | Transform Lambda | CloudWatch Logs only |
| `omniretail-firehose-delivery-role` | Firehose | PutObject to raw bucket, InvokeFunction, KMS, logs |
| `omniretail-glue-etl-role` | Glue crawler + jobs | R/W the three zones + scripts bucket, KMS, Glue catalog |
| `omniretail-scheduler-role` | EventBridge Scheduler | `glue:StartWorkflowRun` on the one workflow only |
| Analyst role | Athena/QuickSight users | LF `SELECT`, PII columns excluded |
| Region-manager role | Regional managers | LF `SELECT` via a region row-filter |

Each role trusts only its service principal and is scoped to specific ARNs — no
wildcards on resources where an ARN is known.

## Fine-grained access (Lake Formation)

The curated location is **registered with Lake Formation**, and the legacy
`IAMAllowedPrincipals` fallback is removed (`MutationType: REPLACE`,
empty default permissions) so LF grants are actually enforced.

### Column-level security (PII masking)

`customer_email` and `card_token` are personally identifiable. The analyst grant
uses a **column wildcard with `ExcludedColumnNames`**, so analysts can `SELECT`
every column *except* those two — they simply don't appear in results.

### Row-level security (regional isolation)

A **`DataCellsFilter`** with `FilterExpression: region = 'US-WEST'` (parameterized
by `ManagerRegion`) limits a regional manager to their own region's rows — and
also excludes the PII columns. Grant one filter per region and map each manager
role to theirs.

### Two layers of RLS

- **Lake Formation** enforces region isolation for anyone querying via Athena.
- **QuickSight RLS** (a permissions dataset mapping users → regions) enforces it
  again at the dashboard layer for SPICE-cached data. See
  [`quicksight/dashboard-design.md`](../quicksight/dashboard-design.md).

### Making the filters actually enforce (two required steps)

Two operational steps are needed after the tables exist — they can't be done
declaratively in the CloudFormation, and skipping them silently *disables*
fine-grained security (verified live during deployment):

1. **Revoke `IAMAllowedPrincipals`.** Glue creates each table with a legacy
   `IAMAllowedPrincipals → ALL` grant. While that grant exists, Lake Formation
   does **not** enforce column/row filters — every IAM principal sees everything.
   Revoke it per curated table so the cell filters take effect:
   ```
   aws lakeformation revoke-permissions \
     --principal DataLakePrincipalIdentifier=IAM_ALLOWED_PRINCIPALS \
     --resource '{"Table":{"DatabaseName":"omniretail_curated","Name":"transactions"}}' \
     --permissions ALL
   ```
   Then grant the admin/analyst/manager principals their intended access.

2. **Give the Lake Formation role KMS decrypt.** Because the lake is SSE-KMS
   encrypted, the `AWSServiceRoleForLakeFormationDataAccess` service-linked role
   must be able to decrypt, or governed queries fail with a KMS 403. The storage
   stack now includes `lakeformation.amazonaws.com` in the CMK key policy; for an
   already-created key, add a grant instead:
   ```
   aws kms create-grant --key-id <cmk> \
     --grantee-principal arn:aws:iam::<acct>:role/aws-service-role/lakeformation.amazonaws.com/AWSServiceRoleForLakeFormationDataAccess \
     --operations Decrypt
   ```

## Operational guardrails

- S3 **Block Public Access** on every bucket; **versioning** enabled to recover
  from bad writes.
- Buckets use `DeletionPolicy: Retain` so tearing down a stack never destroys data.
- Athena **workgroup** enforces an encrypted result location and a per-query
  bytes-scanned ceiling.
- Firehose delivery **CloudWatch logging** captures delivery errors.
