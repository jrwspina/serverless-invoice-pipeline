# serverless-invoice-pipeline

![CI](https://github.com/jrwspina/serverless-invoice-pipeline/actions/workflows/ci.yml/badge.svg)

An event-driven, serverless pipeline that turns invoice PDFs into validated, structured records in DynamoDB, using Amazon Textract for extraction. Clients upload through an HTTP API and poll it for the result.

It's built to stay correct under duplicate events and failures: conditional writes make processing idempotent, failed messages are retried and kept in a dead-letter queue, and invoices that can't be read reliably are flagged for human review.

## Architecture

```mermaid
flowchart LR
    client([Client]) -->|"POST /uploads, GET /uploads/{id}"| api[api Lambda<br/>HTTP API, IAM auth]
    api -->|"upload row / status read"| ddb[(DynamoDB)]
    client -->|"pre-signed POST: PDF"| s3[(S3 bucket)]
    s3 -->|"uploads/*.pdf event"| ingest[ingest Lambda]
    ingest -->|"link upload, conditional put: PENDING"| ddb
    ingest -->|message| sqs[[SQS queue]]
    sqs -->|"3 failed receives"| dlq[[Dead-letter queue]]
    sqs --> process[process Lambda]
    process -->|AnalyzeExpense| textract[Textract]
    process -->|"conditional update: PROCESSED / NEEDS_REVIEW"| ddb
```

## How it works

1. The client calls `POST /uploads`. The **api** function stores an upload row and returns a pre-signed S3 POST (valid 120 s, PDF only, up to 10 MB).
2. The client uploads the PDF with that form; the S3 event triggers **ingest**.
3. **Ingest** checks that the key belongs to an API upload, hashes the file's bytes (sha256 = document ID), links the upload to that document, writes a `PENDING` document row with a conditional put, and sends a message to the queue.
4. **Process** consumes the queue, skips rows that are no longer `PENDING`, and calls Textract.
5. `parse_invoice` validates the fields: `PROCESSED`, or `NEEDS_REVIEW` with the reasons. Process writes the result with a conditional update that only succeeds if the row is still `PENDING`.
6. The client polls `GET /uploads/{upload_id}` until the status is final.

## API

Both routes require IAM (SigV4) auth. The stage is throttled to 1 request/s with a burst of 10.

```
POST /uploads
  201 + Location: /uploads/{upload_id}
  { upload_id, status: "AWAITING_UPLOAD", upload_url, upload_fields, expires_at }
  Upload: multipart POST to upload_url with every upload_fields entry, then `file` last.

GET /uploads/{upload_id}
  200 { upload_id, status, ... }
    AWAITING_UPLOAD  expires_at
    EXPIRED          expires_at        (no file arrived before the URL expired)
    PENDING          document_id
    PROCESSED        document_id, fields
    NEEDS_REVIEW     document_id, fields, review_reasons
  400 upload_id is not a canonical UUID
  404 unknown upload_id
```

Money fields are returned as two-decimal strings (`"162.80"`).

## Design highlights

- **Idempotent end to end.** The document ID is a hash of the file, so re-uploads map to the same row; conditional writes mean only one write can move a row out of `PENDING`.
- **Only API uploads enter the pipeline.** The S3 trigger is limited to the `uploads/` prefix, ingest rejects keys that aren't a canonical upload UUID before reading the file, and an object without a matching upload row is skipped.
- **Status lives in one place.** The document row holds the status; an upload only points to its document. `EXPIRED` is derived at read time, so nothing has to write it and it can't go stale.
- **Failures vs. review.** Processing errors are retried, then kept in a dead-letter queue for an engineer. Invoices that processed but can't be trusted (missing or low-confidence fields) are marked `NEEDS_REVIEW` for a reviewer, and never retried.
- **Structured JSON logs.** api and ingest log the `upload_id`; ingest and process log the `document_id`, plus the SQS `message_id` once a message exists. Together they follow an upload across all three functions.
- **Least-privilege IAM, all in Terraform.** Each function has its own role, scoped to the resources and log group it uses. Every resource is defined in Terraform, including Lambda packaging and the triggers.

## Running it

**Prerequisites:** an AWS account and CLI credentials, Terraform, Python 3.12, `make`, curl 7.75+ (for `--aws-sigv4`).

```bash
# Deploy
make build
cd terraform && terraform init && terraform apply && cd ..

# Unit tests
pip install -r requirements-dev.txt
PYTHONPATH=src/process pytest -v
```

**Try it** (each new PDF costs one Textract call):

```bash
API=$(terraform -chdir=terraform output -raw api_endpoint)
AK=$(aws configure get aws_access_key_id); SK=$(aws configure get aws_secret_access_key)

# 1. Create an upload (the form expires after 120 s, so run step 2 right away)
curl -sS -X POST "$API/uploads" --aws-sigv4 "aws:amz:us-east-1:execute-api" --user "$AK:$SK" > resp.json

# 2. Upload a PDF with the returned form
python scripts/upload.py invoice.pdf

# 3. Poll the status
ID=$(python -c "import json; print(json.load(open('resp.json'))['upload_id'])")
curl -sS "$API/uploads/$ID" --aws-sigv4 "aws:amz:us-east-1:execute-api" --user "$AK:$SK"
```

## Known gaps

- **No `FAILED` status.** If ingest fails before linking an upload, `GET` reports `EXPIRED` even though the file is in S3. Processing failures go to the DLQ without updating the status.
- **Single-page invoices only.** Multi-page PDFs fail processing and end up in the DLQ instead of `NEEDS_REVIEW`.
- **Pre-signed POST isn't single-use.** The form can be reused until it expires; the first upload to link wins.
- **No alarms** (for example on DLQ depth), and Terraform state is local.