import hashlib
import json
import logging
import os
import urllib.parse
import uuid
from pathlib import PurePosixPath

import boto3

QUEUE_URL = os.environ["QUEUE_URL"]
LINK_CONDITION = (
    "attribute_exists(PK) AND (attribute_not_exists(document_id) OR document_id = :doc)"
)

logging.getLogger("botocore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

s3 = boto3.client("s3")
sqs = boto3.client("sqs")
table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])


def lambda_handler(event, context):
    for record in event["Records"]:
        s3_key, upload_id, document_id = None, None, None

        try:
            bucket = record["s3"]["bucket"]["name"]
            s3_key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])

            logger.info(
                "Ingest started",
                extra={
                    "event": "ingest_start",
                    "s3_key": s3_key,
                },
            )

            candidate = PurePosixPath(s3_key).stem

            try:
                valid_key = str(uuid.UUID(candidate)) == candidate
            except ValueError:
                valid_key = False

            if not valid_key:
                logger.warning(
                    "Invalid upload key",
                    extra={
                        "event": "invalid_upload_key",
                        "s3_key": s3_key,
                    },
                )
                continue

            upload_id = candidate

            body = s3.get_object(Bucket=bucket, Key=s3_key)["Body"].read()
            document_id = hashlib.sha256(body).hexdigest()

            try:
                table.update_item(
                    Key={
                        "PK": f"UPLOAD#{upload_id}",
                        "SK": "METADATA",
                    },
                    UpdateExpression="SET document_id = :doc",
                    ExpressionAttributeValues={":doc": document_id},
                    ConditionExpression=LINK_CONDITION,
                    ReturnValuesOnConditionCheckFailure="ALL_OLD",
                )
            except table.meta.client.exceptions.ConditionalCheckFailedException as e:
                item = e.response.get("Item")

                if not item:
                    logger.warning(
                        "Upload not found",
                        extra={
                            "event": "upload_not_found",
                            "s3_key": s3_key,
                            "upload_id": upload_id,
                            "document_id": document_id,
                        },
                    )
                    continue
                else:
                    logger.warning(
                        "Upload already linked to a different document",
                        extra={
                            "event": "link_conflict",
                            "s3_key": s3_key,
                            "upload_id": upload_id,
                            "document_id": document_id,
                            "existing_document_id": item["document_id"]["S"],
                        },
                    )
            else:
                logger.info(
                    "Upload linked to document",
                    extra={
                        "event": "upload_linked",
                        "s3_key": s3_key,
                        "upload_id": upload_id,
                        "document_id": document_id,
                    },
                )

            should_send = True

            try:
                table.put_item(
                    Item={
                        "PK": f"DOC#{document_id}",
                        "SK": "METADATA",
                        "s3_key": s3_key,
                        "document_id": document_id,
                        "status": "PENDING",
                    },
                    ConditionExpression="attribute_not_exists(PK)",
                    ReturnValuesOnConditionCheckFailure="ALL_OLD",
                )
            except table.meta.client.exceptions.ConditionalCheckFailedException as e:
                status = e.response["Item"]["status"]["S"]
                if status == "PENDING":
                    logger.info(
                        "Row already exists and status is PENDING.",
                        extra={
                            "event": "duplicate_pending",
                            "s3_key": s3_key,
                            "upload_id": upload_id,
                            "document_id": document_id,
                        },
                    )
                else:
                    should_send = False

                    logger.info(
                        "Row already exists and has been processed already.",
                        extra={
                            "event": "duplicate_skipped",
                            "s3_key": s3_key,
                            "upload_id": upload_id,
                            "document_id": document_id,
                            "status": status,
                        },
                    )
            else:
                logger.info(
                    "Row created.",
                    extra={
                        "event": "row_created",
                        "s3_key": s3_key,
                        "upload_id": upload_id,
                        "document_id": document_id,
                    },
                )

            if should_send:
                message_response = sqs.send_message(
                    QueueUrl=QUEUE_URL,
                    MessageBody=json.dumps(
                        {
                            "s3_key": s3_key,
                            "document_id": document_id,
                            "bucket": bucket,
                        }
                    ),
                )

                message_id = message_response["MessageId"]

                logger.info(
                    "Message sent to queue.",
                    extra={
                        "event": "message_sent",
                        "s3_key": s3_key,
                        "upload_id": upload_id,
                        "document_id": document_id,
                        "message_id": message_id,
                    },
                )
        except Exception:
            logger.exception(
                "Unexpected error while ingesting file.",
                extra={
                    "event": "ingest_exception",
                    "s3_key": s3_key,
                    "upload_id": upload_id,
                    "document_id": document_id,
                },
            )
            raise
