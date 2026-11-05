import json
from pathlib import Path

import boto3

textract = boto3.client("textract")
account_id = boto3.client("sts").get_caller_identity()["Account"]

BUCKET = f"doc-pipeline-uploads-{account_id}"
KEY = "sample-invoice.pdf"
REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURE_PATH = REPO_ROOT / "tests" / "fixtures" / "analyze_expense_sample_invoice.json"

FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)

document = {
    "S3Object": {
        "Bucket": BUCKET,
        "Name": KEY,
    }
}

response = textract.analyze_expense(Document=document)

response.pop("ResponseMetadata")
with open(file=FIXTURE_PATH, mode="w", encoding="utf-8") as f:
    json.dump(response, f, indent=2)

print(FIXTURE_PATH)
