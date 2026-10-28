from handler import lambda_handler

event = {
    "Records": [
        {
            "s3": {
                "bucket": {"name": "doc-pipeline-uploads-ACCOUNT_ID"},
                "object": {"key": "sample-invoice.pdf"},
            }
        }
    ],
}

lambda_handler(event, None)
