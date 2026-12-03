from datetime import datetime, timedelta, timezone
import json
import logging
import os
import uuid

import boto3

TABLE_NAME = os.environ["TABLE_NAME"]
BUCKET_NAME = os.environ["BUCKET_NAME"]
UPLOAD_PREFIX = os.environ["UPLOAD_PREFIX"]
UPLOAD_URL_EXPIRY_SECONDS = int(os.environ["UPLOAD_URL_EXPIRY_SECONDS"])
MAX_UPLOAD_BYTES = int(os.environ["MAX_UPLOAD_BYTES"])
STATUS_AWAITING_UPLOAD = "AWAITING_UPLOAD"

logging.getLogger("botocore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

table = boto3.resource("dynamodb").Table(TABLE_NAME)
s3 = boto3.client("s3")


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


def _response(status_code, body, headers=None):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            **(headers or {}),
        },
        "body": json.dumps(body),
    }


def lambda_handler(event, context):
    route = event["routeKey"]

    if route == "POST /uploads":
        return create_upload()

    return _response(404, {"message": "not found"})
