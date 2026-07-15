#!/usr/bin/env python3
"""
OmniRetail synthetic transaction generator (online + in-store orders).

Two modes:
  --dry-run   write local newline-delimited JSON, exactly like the S3 raw zone
              (stdlib only — no AWS needed; this powers the committed samples)
  --stream    send records to an Amazon Data Firehose stream via PutRecordBatch

"""
from __future__ import annotations

import argparse
import json
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

# --- Reference data: a small but believable catalog and store network. ---
REGIONS = ["US-WEST", "US-EAST", "EU-CENTRAL", "APAC"]
CHANNELS = ["ONLINE", "IN_STORE"]
LOYALTY_TIERS = ["NONE", "SILVER", "GOLD", "PLATINUM"]
PAYMENT_METHODS = ["CARD", "WALLET", "CASH", "GIFT_CARD"]
CURRENCY_BY_REGION = {
    "US-WEST": "USD",
    "US-EAST": "USD",
    "EU-CENTRAL": "EUR",
    "APAC": "SGD",
}

# sku, name, category, unit_price
CATALOG = [
    ("SKU-1001", "Aurora Wireless Headphones", "Electronics", 89.99),
    ("SKU-1002", "Nimbus Bluetooth Speaker", "Electronics", 49.99),
    ("SKU-1003", "Vertex 4K Action Camera", "Electronics", 199.99),
    ("SKU-2001", "TrailBlaze Running Shoes", "Footwear", 74.50),
    ("SKU-2002", "Summit Hiking Boots", "Footwear", 129.00),
    ("SKU-3001", "EverWarm Down Jacket", "Apparel", 159.00),
    ("SKU-3002", "Breeze Cotton T-Shirt", "Apparel", 19.99),
    ("SKU-3003", "Flux Athletic Leggings", "Apparel", 39.99),
    ("SKU-4001", "PureBrew Coffee Maker", "Home", 64.99),
    ("SKU-4002", "GlowNest Smart Bulb 4-Pack", "Home", 34.99),
    ("SKU-5001", "DailyGreens Multivitamin", "Grocery", 14.49),
    ("SKU-5002", "Artisan Dark Chocolate Bar", "Grocery", 4.25),
]

FIRST_NAMES = ["jane", "omar", "li", "sara", "diego", "amina", "noah", "yuki", "ben", "clara"]
LAST_NAMES = ["doe", "khan", "wei", "smith", "garcia", "patel", "muller", "tanaka", "brown", "rossi"]


def _rng(seed: int | None) -> random.Random:
    return random.Random(seed)


def _random_customer(rng: random.Random) -> dict:
    first = rng.choice(FIRST_NAMES)
    last = rng.choice(LAST_NAMES)
    cust_num = rng.randint(1, 5000)
    return {
        "customer_id": f"CUST-{cust_num:06d}",
        "email": f"{first}.{last}{cust_num}@example.com",  # PII — masked by Lake Formation
        "loyalty_tier": rng.choices(LOYALTY_TIERS, weights=[50, 25, 18, 7])[0],
    }


def _random_order(rng: random.Random, ts: datetime) -> dict:
    region = rng.choice(REGIONS)
    channel = rng.choices(CHANNELS, weights=[62, 38])[0]
    currency = CURRENCY_BY_REGION[region]

    line_count = rng.choices([1, 2, 3, 4, 5], weights=[40, 27, 18, 10, 5])[0]
    items = []
    subtotal = 0.0
    for _ in range(line_count):
        sku, name, category, unit_price = rng.choice(CATALOG)
        qty = rng.choices([1, 2, 3], weights=[70, 22, 8])[0]
        line_revenue = round(unit_price * qty, 2)
        subtotal += line_revenue
        items.append(
            {
                "sku": sku,
                "product_name": name,
                "category": category,
                "quantity": qty,
                "unit_price": unit_price,
                "line_revenue": line_revenue,
            }
        )

    subtotal = round(subtotal, 2)
    discount = round(subtotal * rng.choice([0.0, 0.0, 0.05, 0.10, 0.15]), 2)  # promo on ~30% of orders
    taxable = max(subtotal - discount, 0.0)
    tax = round(taxable * 0.08, 2)
    net_revenue = round(taxable, 2)
    order_total = round(taxable + tax, 2)

    payment_method = rng.choice(PAYMENT_METHODS if channel == "IN_STORE" else PAYMENT_METHODS[:2])

    return {
        "order_id": str(uuid.UUID(int=rng.getrandbits(128))),
        "transaction_ts": ts.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "channel": channel,
        "store_id": None if channel == "ONLINE" else f"STORE-{rng.randint(1, 60):03d}",
        "region": region,
        "customer": _random_customer(rng),
        "payment": {
            "method": payment_method,
            "card_token": None if payment_method == "CASH" else f"tok_{uuid.UUID(int=rng.getrandbits(128)).hex[:16]}",  # PII
        },
        "currency": currency,
        "items": items,
        "item_count": line_count,
        "subtotal": subtotal,
        "discount_amount": discount,
        "tax_amount": tax,
        "net_revenue": net_revenue,
        "order_total": order_total,
    }


def generate(records: int, days_back: int, seed: int | None):
    """Yield `records` orders spread across the last `days_back` days."""
    rng = _rng(seed)
    # Fixed clock when seeded, so committed samples stay reproducible.
    now = datetime.now(timezone.utc) if seed is None else datetime(2026, 7, 13, 18, 0, tzinfo=timezone.utc)
    for _ in range(records):
        offset = timedelta(
            days=rng.randint(0, max(days_back - 1, 0)),
            hours=rng.randint(0, 23),
            minutes=rng.randint(0, 59),
            seconds=rng.randint(0, 59),
        )
        yield _random_order(rng, now - offset)


def write_local(orders, out_dir: str, per_file: int) -> None:
    """Write JSONL files that look just like the Firehose raw zone."""
    os.makedirs(out_dir, exist_ok=True)
    buf, file_idx, total = [], 0, 0

    def flush():
        nonlocal buf, file_idx
        if not buf:
            return
        path = os.path.join(out_dir, f"transactions_sample_{file_idx:03d}.jsonl")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(json.dumps(o, separators=(",", ":")) for o in buf) + "\n")
        print(f"  wrote {len(buf):>4} records -> {path}")
        buf, file_idx = [], file_idx + 1

    for order in orders:
        buf.append(order)
        total += 1
        if len(buf) >= per_file:
            flush()
    flush()
    print(f"Done. {total} records across {file_idx} file(s) in {out_dir}")


def send_to_firehose(orders, stream_name: str, batch_size: int) -> None:
    """Send records to Amazon Data Firehose (needs boto3 + AWS creds)."""
    import boto3  # imported here so --dry-run needs no AWS SDK

    client = boto3.client("firehose")
    batch, sent = [], 0
    for order in orders:
        # Newline-terminate so the transform Lambda / SerDe can split records.
        batch.append({"Data": (json.dumps(order, separators=(",", ":")) + "\n").encode("utf-8")})
        if len(batch) >= batch_size:
            client.put_record_batch(DeliveryStreamName=stream_name, Records=batch)
            sent += len(batch)
            print(f"  sent {sent} records...")
            batch = []
    if batch:
        client.put_record_batch(DeliveryStreamName=stream_name, Records=batch)
        sent += len(batch)
    print(f"Done. Streamed {sent} records to Firehose '{stream_name}'.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic OmniRetail transactions.")
    parser.add_argument("--records", type=int, default=500, help="number of orders to generate")
    parser.add_argument("--days-back", type=int, default=14, help="spread events across the last N days")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed for reproducible sample data")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="write local JSONL instead of calling AWS")
    mode.add_argument("--stream", metavar="STREAM_NAME", help="Firehose delivery stream to send to")
    parser.add_argument("--out", default="data/sample/", help="output dir for --dry-run")
    parser.add_argument("--per-file", type=int, default=125, help="records per file for --dry-run")
    parser.add_argument("--batch-size", type=int, default=50, help="records per PutRecordBatch call")
    args = parser.parse_args()

    orders = generate(args.records, args.days_back, args.seed)
    if args.dry_run:
        print(f"Generating {args.records} records -> {args.out} (seed={args.seed})")
        write_local(orders, args.out, args.per_file)
    else:
        print(f"Streaming {args.records} records -> Firehose '{args.stream}'")
        send_to_firehose(orders, args.stream, args.batch_size)


if __name__ == "__main__":
    main()
