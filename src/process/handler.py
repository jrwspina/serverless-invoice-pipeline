import json
import os

import boto3

TABLE_NAME = os.environ["TABLE_NAME"]

table = boto3.resource("dynamodb").Table(TABLE_NAME)
textract = boto3.client("textract")


def lambda_handler(event, context):
    for record in event["Records"]:
        body = json.loads(record["body"])
        doc_id = body["document_id"]

        key = {
            "PK": f"DOC#{doc_id}",
            "SK": "METADATA",
        }

        response = table.get_item(Key=key)

        if "Item" not in response:
            print(f"row not found | {doc_id} not found in {TABLE_NAME}")
            continue

        item = response["Item"]

        if item["status"] != "PENDING":
            print(f"row status not PENDING | {doc_id} status is {item['status']}")
            continue

        print(f"would process: {doc_id}")

    return {"batchItemFailures": []}
