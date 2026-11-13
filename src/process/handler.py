import json
import logging
import os

import boto3

from parsing import parse_invoice

TABLE_NAME = os.environ["TABLE_NAME"]

logging.getLogger("botocore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)
table = boto3.resource("dynamodb").Table(TABLE_NAME)
textract = boto3.client("textract")


def lambda_handler(event, context):
    batch_item_failures = []

    for record in event["Records"]:
        document_id = None
        message_id = record["messageId"]
        try:
            body = json.loads(record["body"])
            document_id = body["document_id"]

            logger.info(
                "Record started",
                extra={
                    "event": "process_start",
                    "document_id": document_id,
                    "message_id": message_id,
                },
            )

            key = {
                "PK": f"DOC#{document_id}",
                "SK": "METADATA",
            }

            table_response = table.get_item(Key=key)

            if "Item" not in table_response:
                logger.warning(
                    "Row not found",
                    extra={
                        "event": "row_not_found",
                        "document_id": document_id,
                        "message_id": message_id,
                    },
                )
                continue

            item = table_response["Item"]

            if item["status"] != "PENDING":
                item_status = item["status"]
                logger.info(
                    "Row status not PENDING.",
                    extra={
                        "event": "row_not_pending",
                        "document_id": document_id,
                        "message_id": message_id,
                        "status": item_status,
                    },
                )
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
            dropped_fields = parsed_result["dropped_fields"]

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
                item_status = e.response["Item"]["status"]["S"]
                logger.info(
                    "Row status not PENDING during write.",
                    extra={
                        "event": "write_blocked",
                        "document_id": document_id,
                        "message_id": message_id,
                        "status": item_status,
                        "parsed_status": status,
                    },
                )
                continue

            logger.info(
                "Record processed.",
                extra={
                    "event": "row_written",
                    "document_id": document_id,
                    "message_id": message_id,
                    "status": status,
                },
            )

            for dropped_field in dropped_fields:
                logger.info(
                    "Dropped optional field.",
                    extra={
                        "event": "optional_field_dropped",
                        "document_id": document_id,
                        "message_id": message_id,
                        "status": status,
                        **dropped_field,
                    },
                )

        except Exception:
            logger.exception(
                "Unexpected error while processing message.",
                extra={
                    "event": "process_exception",
                    "document_id": document_id,
                    "message_id": message_id,
                },
            )

            failure = {
                "itemIdentifier": message_id,
            }

            batch_item_failures.append(failure)

    return {"batchItemFailures": batch_item_failures}
