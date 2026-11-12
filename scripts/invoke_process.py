import json
import logging

import boto3

from handler import lambda_handler

logging.basicConfig(level=logging.INFO)

account_id = boto3.client("sts").get_caller_identity()["Account"]

message_body = {
    "document_id": "a84e61522fb24e4dc1b9732e1f4bf3b72cfe78b0541d3178ad7d8a0fbf55c8c6",
    "s3_key": "sample-invoice.pdf",
    "bucket": f"doc-pipeline-uploads-{account_id}",
}

missing_document_id_body = {
    "s3_key": "sample-invoice.pdf",
    "bucket": f"doc-pipeline-uploads-{account_id}",
}

fake_document_id_body = {
    "document_id": "a84e61522fb24e4dc1b9732e1f4bf3b72cfe78b0541d3178ad7d8a0fbf55c8c7",
    "s3_key": "sample-invoice.pdf",
    "bucket": f"doc-pipeline-uploads-{account_id}",
}

event = {
    "Records": [
        {
            "messageId": "local-test-1",
            "body": json.dumps(message_body),
        },
        {
            "messageId": "missing-document-id-test",
            "body": json.dumps(missing_document_id_body),
        },
        {
            "messageId": "fake-document-id-test",
            "body": json.dumps(fake_document_id_body),
        },
    ],
}

print(lambda_handler(event, None))
