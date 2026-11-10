import boto3

from handler import lambda_handler

account_id = boto3.client("sts").get_caller_identity()["Account"]

event = {
    "Records": [
        {
            "s3": {
                "bucket": {"name": f"doc-pipeline-uploads-{account_id}"},
                "object": {"key": "sample-invoice.pdf"},
            }
        }
    ],
}

lambda_handler(event, None)
