import json
import os

import boto3

from parsing import parse_invoice

TABLE_NAME = os.environ["TABLE_NAME"]

table = boto3.resource("dynamodb").Table(TABLE_NAME)
textract = boto3.client("textract")


def lambda_handler(event, context):
    batch_item_failures = []

    for record in event["Records"]:
        try:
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

            fields = parsed_result["fields"]
            status = parsed_result["status"]
            review_reasons = parsed_result["review_reasons"]

            try:
                table.update_item(
                    Key=key,
                    UpdateExpression="SET #s = :status, #f = :fields, review_reasons = :review_reasons",
                    ExpressionAttributeNames={
                        "#s": "status",
                        "#f": "fields",
                    },
                    ExpressionAttributeValues={
                        ":status": status,
                        ":fields": fields,
                        ":review_reasons": review_reasons,
                        ":expected_status": "PENDING",
                    },
                    ConditionExpression="#s = :expected_status",
                    ReturnValuesOnConditionCheckFailure="ALL_OLD",
                )
            except table.meta.client.exceptions.ConditionalCheckFailedException as e:
                print(
                    f"row status not PENDING during write | {doc_id} status is {e.response['Item']['status']['S']}"
                )
                continue

            print(f"{doc_id} parsed and written, status: {status}.")
        except Exception as e:
            message_id = record["messageId"]
            failure = {
                "itemIdentifier": message_id,
            }
            print(f"failed | {message_id} | {e!r}")
            batch_item_failures.append(failure)

    return {"batchItemFailures": batch_item_failures}
