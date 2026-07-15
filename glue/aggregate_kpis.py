"""
Glue ETL — aggregate zone (curated -> KPI tables)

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
    ["JOB_NAME", "CURATED_DATABASE", "AGGREGATED_DATABASE", "AGGREGATED_PATH"],
)

sc = SparkContext()
glue_context = GlueContext(sc)
spark = glue_context.spark_session
job = Job(glue_context)
job.init(ARGS["JOB_NAME"], ARGS)

aggregated_path = ARGS["AGGREGATED_PATH"].rstrip("/")
curated_db = ARGS["CURATED_DATABASE"]


def write_aggregated(df, table_name):
    """Write Parquet AND register/update the table in the Glue Catalog."""
    dyf = DynamicFrame.fromDF(df, glue_context, table_name)
    sink = glue_context.getSink(
        connection_type="s3",
        path=f"{aggregated_path}/{table_name}/",
        enableUpdateCatalog=True,
        updateBehavior="UPDATE_IN_DATABASE",
        partitionKeys=["sale_date"],
        compression="snappy",
    )
    sink.setCatalogInfo(catalogDatabase=ARGS["AGGREGATED_DATABASE"], catalogTableName=table_name)
    sink.setFormat("glueparquet")
    sink.writeFrame(dyf)


transactions = glue_context.create_dynamic_frame.from_catalog(
    database=curated_db, table_name="transactions", transformation_ctx="transactions"
).toDF().withColumn("sale_date", F.to_date("transaction_ts"))

order_items = glue_context.create_dynamic_frame.from_catalog(
    database=curated_db, table_name="order_items", transformation_ctx="order_items"
).toDF().withColumn("sale_date", F.to_date("transaction_ts"))

# Daily sales by region + channel.
daily_sales = (
    transactions.groupBy("sale_date", "region", "channel")
    .agg(
        F.countDistinct("order_id").alias("order_count"),
        F.sum("order_total").cast("decimal(14,2)").alias("gross_revenue"),
        F.sum("net_revenue").cast("decimal(14,2)").alias("net_revenue"),
        F.sum("item_count").alias("units_sold"),
        F.avg("order_total").cast("decimal(12,2)").alias("avg_order_value"),
    )
    # sale_date is the partition key, so put it last.
    .select("region", "channel", "order_count", "gross_revenue", "net_revenue",
            "units_sold", "avg_order_value", "sale_date")
)
write_aggregated(daily_sales, "daily_sales_by_region_channel")

# Top products per day + region.
top_products = (
    order_items.groupBy("sale_date", "region", "sku", "product_name", "category")
    .agg(
        F.sum("quantity").alias("units_sold"),
        F.sum("line_revenue").cast("decimal(14,2)").alias("revenue"),
    )
    .select("region", "sku", "product_name", "category", "units_sold", "revenue", "sale_date")
)
write_aggregated(top_products, "top_products_daily")

print(f"Aggregated {daily_sales.count()} sales rows and {top_products.count()} product rows -> {aggregated_path}")

job.commit()
