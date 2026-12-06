import json
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import boto3

TABLE_NAME = os.environ["TABLE_NAME"]
BUCKET_NAME = os.environ["BUCKET_NAME"]
UPLOAD_PREFIX = os.environ["UPLOAD_PREFIX"]
UPLOAD_URL_EXPIRY_SECONDS = int(os.environ["UPLOAD_URL_EXPIRY_SECONDS"])
MAX_UPLOAD_BYTES = int(os.environ["MAX_UPLOAD_BYTES"])
STATUS_AWAITING_UPLOAD = "AWAITING_UPLOAD"
STATUS_EXPIRED = "EXPIRED"
STATUS_PENDING = "PENDING"
STATUS_NEEDS_REVIEW = "NEEDS_REVIEW"
MONEY_FIELDS = {"subtotal", "total", "tax"}

logging.getLogger("botocore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

table = boto3.resource("dynamodb").Table(TABLE_NAME)
s3 = boto3.client("s3")


def _response(status_code, body, headers=None):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            **(headers or {}),
        },
        "body": json.dumps(body),
    }


def _serialize_value(key, value):
    if key in MONEY_FIELDS and isinstance(value, Decimal):
        return f"{value:.2f}"
    if isinstance(value, Decimal):
        return str(value)
    return value


def _serialize_fields(fields):
    return {key: _serialize_value(key, value) for key, value in fields.items()}


def _is_canonical_uuid(value: str) -> bool:
    try:
        return str(uuid.UUID(value)) == value
    except ValueError:
        return False


def create_upload():
    upload_id = str(uuid.uuid4())
    s3_key = f"{UPLOAD_PREFIX}{upload_id}.pdf"

    now = datetime.now(timezone.utc)
    created_at = now.isoformat()
    expires_at = (now + timedelta(seconds=UPLOAD_URL_EXPIRY_SECONDS)).isoformat()

    table.put_item(
        Item={
            "PK": f"UPLOAD#{upload_id}",
            "SK": "METADATA",
            "s3_key": s3_key,
            "upload_id": upload_id,
            "status": STATUS_AWAITING_UPLOAD,
            "created_at": created_at,
            "expires_at": expires_at,
        },
    )

    presigned_post = s3.generate_presigned_post(
        Bucket=BUCKET_NAME,
        Key=s3_key,
        Fields={
            "Content-Type": "application/pdf",
        },
        Conditions=[
            {"Content-Type": "application/pdf"},
            ["content-length-range", 1, MAX_UPLOAD_BYTES],
        ],
        ExpiresIn=UPLOAD_URL_EXPIRY_SECONDS,
    )

    logger.info(
        "Upload created",
        extra={
            "event": "upload_created",
            "s3_key": s3_key,
            "upload_id": upload_id,
        },
    )

    return _response(
        status_code=201,
        body={
            "upload_id": upload_id,
            "upload_url": presigned_post["url"],
            "upload_fields": presigned_post["fields"],
            "status": STATUS_AWAITING_UPLOAD,
            "expires_at": expires_at,
        },
        headers={"Location": f"/uploads/{upload_id}"},
    )


def get_upload(upload_id: str):
    if not _is_canonical_uuid(upload_id):
        logger.info(
            "Invalid upload id",
            extra={
                "event": "invalid_upload_id",
                "upload_id": upload_id,
            },
        )
        return _response(
            400,
            {
                "message": "invalid upload_id",
                "upload_id": upload_id,
            },
        )

    table_response = table.get_item(
        Key={
            "PK": f"UPLOAD#{upload_id}",
            "SK": "METADATA",
        }
    )

    if "Item" not in table_response:
        logger.info(
            "Upload not found",
            extra={
                "event": "upload_not_found",
                "upload_id": upload_id,
            },
        )
        return _response(
            404,
            {
                "message": "not found",
                "upload_id": upload_id,
            },
        )

    upload_item = table_response["Item"]
    document_id = upload_item.get("document_id")

    if document_id:
        body = {"upload_id": upload_id, "document_id": document_id}

        doc_response = table.get_item(
            Key={
                "PK": f"DOC#{document_id}",
                "SK": "METADATA",
            }
        )

        doc_item = doc_response.get("Item")

        if not doc_item:
            logger.info(
                "Upload read",
                extra={
                    "event": "upload_read",
                    "upload_id": upload_id,
                    "document_id": document_id,
                    "status": STATUS_PENDING,
                },
            )
            body["status"] = STATUS_PENDING
            return _response(200, body)

        body["status"] = doc_item["status"]

        logger.info(
            "Upload read",
            extra={
                "event": "upload_read",
                "upload_id": upload_id,
                "document_id": document_id,
                "status": body["status"],
            },
        )

        if "fields" in doc_item:
            body["fields"] = _serialize_fields(doc_item["fields"])

        if body["status"] == STATUS_NEEDS_REVIEW:
            body["review_reasons"] = doc_item.get("review_reasons", [])

        return _response(200, body)

    status = STATUS_AWAITING_UPLOAD

    expires_at = datetime.fromisoformat(upload_item["expires_at"])
    now = datetime.now(timezone.utc)

    if now >= expires_at:
        status = STATUS_EXPIRED

    logger.info(
        "Upload read",
        extra={
            "event": "upload_read",
            "upload_id": upload_id,
            "status": status,
        },
    )

    return _response(
        200,
        {
            "upload_id": upload_id,
            "status": status,
            "expires_at": upload_item["expires_at"],
        },
    )


def lambda_handler(event, context):
    route = event["routeKey"]

    if route == "POST /uploads":
        return create_upload()

    if route == "GET /uploads/{upload_id}":
        upload_id = event["pathParameters"]["upload_id"]
        return get_upload(upload_id)

    return _response(404, {"message": "not found"})
