"""
Glue ETL — curate zone (raw JSON -> partitioned Parquet)
"""
import sys

from awsglue.context import GlueContext
from awsglue.dynamicframe import DynamicFrame
from awsglue.job import Job
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from pyspark.sql import functions as F

ARGS = getResolvedOptions(
    sys.argv,
    ["JOB_NAME", "RAW_DATABASE", "RAW_TABLE", "CURATED_DATABASE", "CURATED_PATH"],
)

sc = SparkContext()
glue_context = GlueContext(sc)
spark = glue_context.spark_session
job = Job(glue_context)
job.init(ARGS["JOB_NAME"], ARGS)

curated_path = ARGS["CURATED_PATH"].rstrip("/")
PARTITIONS = ["year", "month", "day", "region"]


def write_curated(df, table_name):
    """Write Parquet AND register/update the table in the Glue Catalog."""
    dyf = DynamicFrame.fromDF(df, glue_context, table_name)
    sink = glue_context.getSink(
        connection_type="s3",
        path=f"{curated_path}/{table_name}/",
        enableUpdateCatalog=True,
        updateBehavior="UPDATE_IN_DATABASE",
        partitionKeys=PARTITIONS,
        compression="snappy",
    )
    sink.setCatalogInfo(catalogDatabase=ARGS["CURATED_DATABASE"], catalogTableName=table_name)
    sink.setFormat("glueparquet")
    sink.writeFrame(dyf)


# Read raw events; bookmarks skip files we've already processed.
raw_dyf = glue_context.create_dynamic_frame.from_catalog(
    database=ARGS["RAW_DATABASE"],
    table_name=ARGS["RAW_TABLE"],
    transformation_ctx="raw_dyf",
)
raw = raw_dyf.toDF()

if raw.rdd.isEmpty():
    print("Nothing new to process. Exiting.")
    job.commit()
    sys.exit(0)

# Type the timestamp, derive partition columns, drop replayed duplicates.
conformed = (
    raw.withColumn("transaction_ts", F.to_timestamp("transaction_ts"))
    .withColumn("year", F.date_format("transaction_ts", "yyyy"))
    .withColumn("month", F.date_format("transaction_ts", "MM"))
    .withColumn("day", F.date_format("transaction_ts", "dd"))
    .dropDuplicates(["order_id"])  # Firehose is at-least-once
    .filter(F.col("order_id").isNotNull() & F.col("region").isNotNull())
)

# Order grain.
transactions = conformed.select(
    "order_id",
    "transaction_ts",
    "channel",
    "store_id",
    "region",
    F.col("customer.customer_id").alias("customer_id"),
    F.col("customer.email").alias("customer_email"),          # PII — masked by Lake Formation
    F.col("customer.loyalty_tier").alias("loyalty_tier"),
    F.col("payment.method").alias("payment_method"),
    F.col("payment.card_token").alias("card_token"),          # PII — masked by Lake Formation
    "currency",
    "item_count",
    F.col("subtotal").cast("decimal(12,2)").alias("subtotal"),
    F.col("discount_amount").cast("decimal(12,2)").alias("discount_amount"),
    F.col("tax_amount").cast("decimal(12,2)").alias("tax_amount"),
    F.col("net_revenue").cast("decimal(12,2)").alias("net_revenue"),
    F.col("order_total").cast("decimal(12,2)").alias("order_total"),
    "year",
    "month",
    "day",
)
write_curated(transactions, "transactions")

# Line grain — one row per item.
order_items = (
    conformed.select(
        "order_id",
        "transaction_ts",
        "channel",
        "region",
        F.explode("items").alias("item"),
        "year",
        "month",
        "day",
    )
    .select(
        "order_id",
        "transaction_ts",
        "channel",
        "region",
        F.col("item.sku").alias("sku"),
        F.col("item.product_name").alias("product_name"),
        F.col("item.category").alias("category"),
        F.col("item.quantity").cast("int").alias("quantity"),
        F.col("item.unit_price").cast("decimal(12,2)").alias("unit_price"),
        F.col("item.line_revenue").cast("decimal(12,2)").alias("line_revenue"),
        "year",
        "month",
        "day",
    )
)
write_curated(order_items, "order_items")

print(f"Curated {transactions.count()} orders and {order_items.count()} line items -> {curated_path}")

job.commit()
