"""Separate Lambda entry point. No API routing, S3 access or event-supplied seller."""
import logging
import os

import boto3

from app.repositories.dynamo import DynamoStore
from app.services.monitor import refresh


def daily(table) -> dict[str, int]:
    completed = failures = 0
    for store in DynamoStore.subscriptions(table):
        try:
            snapshots = store.metadata()
        except Exception:
            failures += 1
            continue
        for snapshot in snapshots:
            try:
                refresh(store, store.get(snapshot.dataset_id), True)
                completed += 1
            except Exception:
                failures += 1
    logging.getLogger().warning("Daily monitor completed=%d failures=%d", completed, failures)
    if failures:
        raise RuntimeError("Monitoring incomplete. Retry safely.")
    return {"completed": completed}


def handler(event, context):
    if (event.get("source") != "aws.events" or event.get("detail-type") != "Scheduled Event"
            or event.get("resources") != [os.environ["RULE_ARN"]]):
        raise ValueError("Unexpected invocation")
    table = boto3.resource("dynamodb", region_name="ap-south-1").Table(os.environ["TABLE_NAME"])
    return daily(table)
