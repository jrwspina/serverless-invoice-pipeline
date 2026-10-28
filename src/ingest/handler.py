import hashlib
import json
import os
import urllib.parse

import boto3

s3 = boto3.client("s3")
sqs = boto3.client("sqs")
table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
QUEUE_URL = os.environ["QUEUE_URL"]


def lambda_handler(event, context):
    for record in event["Records"]:
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])

        body = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
        doc_id = hashlib.sha256(body).hexdigest()

        should_send = True

        try:
            table.put_item(
                Item={
                    "PK": f"DOC#{doc_id}",
                    "SK": "METADATA",
                    "document_id": doc_id,
                    "s3_key": key,
                    "status": "PENDING",
                },
                ConditionExpression="attribute_not_exists(PK)",
                ReturnValuesOnConditionCheckFailure="ALL_OLD",
            )
        except table.meta.client.exceptions.ConditionalCheckFailedException as e:
            if e.response["Item"]["status"]["S"] != "PENDING":
                should_send = False

        if should_send:
            sqs.send_message(
                QueueUrl=QUEUE_URL,
                MessageBody=json.dumps(
                    {
                        "document_id": doc_id,
                        "s3_key": key,
                        "bucket": bucket,
                    }
                ),
            )
