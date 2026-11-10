import json
import os

import boto3

from parsing import parse_invoice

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

        table_response = table.get_item(Key=key)

        if "Item" not in table_response:
            print(f"row not found | {doc_id} not found in {TABLE_NAME}")
            continue

        item = table_response["Item"]

        if item["status"] != "PENDING":
            print(f"row status not PENDING | {doc_id} status is {item['status']}")
            continue

        document = {
            "S3Object": {
                "Bucket": body["bucket"],
                "Name": body["s3_key"],
            }
        }

        textract_response = textract.analyze_expense(Document=document)

        parsed_result = parse_invoice(textract_response)

        print(parsed_result)

    return {"batchItemFailures": []}
