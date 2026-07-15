"""
Amazon Data Firehose inline transform
"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def handler(event, context):
    now = _now_iso()
    ingest_date = now[:10]  # YYYY-MM-DD, our partition key
    output = []

    for record in event["records"]:
        record_id = record["recordId"]
        try:
            payload = base64.b64decode(record["data"]).decode("utf-8").strip()
            if not payload:
                output.append({"recordId": record_id, "result": "Dropped", "data": record["data"]})
                continue

            order = json.loads(payload)
            order["ingest_ts"] = now
            order["ingest_date"] = ingest_date

            # Trailing newline keeps records separable once Firehose concatenates them.
            transformed = (json.dumps(order, separators=(",", ":")) + "\n").encode("utf-8")
            output.append(
                {
                    "recordId": record_id,
                    "result": "Ok",
                    "data": base64.b64encode(transformed).decode("utf-8"),
                    "metadata": {"partitionKeys": {"ingest_date": ingest_date}},
                }
            )
        except (ValueError, KeyError):
            # Goes to the raw/_errors prefix for later inspection.
            output.append({"recordId": record_id, "result": "ProcessingFailed", "data": record["data"]})

    return {"records": output}
