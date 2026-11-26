# serverless-invoice-pipeline

An event-driven, serverless pipeline that turns invoice PDFs uploaded to S3 into validated, structured records in DynamoDB, using Amazon Textract for extraction.

It's built to stay correct under duplicate events and failures: conditional writes make processing idempotent, failed messages are retried and kept in a dead-letter queue, and invoices that can't be read reliably are flagged for human review.

## Architecture

```mermaid
flowchart LR
    client([Client]) -->|upload PDF| s3[(S3 bucket)]
    s3 -->|upload event| ingest[ingest Lambda]
    ingest -->|"conditional put: PENDING"| ddb[(DynamoDB)]
    ingest -->|message| sqs[[SQS queue]]
    sqs -->|"3 failed receives"| dlq[[Dead-letter queue]]
    sqs --> process[process Lambda]
    process -->|AnalyzeExpense| textract[Textract]
    process -->|"conditional update: PROCESSED / NEEDS_REVIEW"| ddb
```

## How it works

1. A client uploads a PDF to S3; the upload event triggers **ingest**.
2. **Ingest** hashes the file's bytes (sha256 = document ID), writes a `PENDING` row with a conditional put, and sends a message to the queue.
3. **Process** consumes the queue, skips rows that are no longer `PENDING`, and calls Textract.
4. `parse_invoice` validates the fields: `PROCESSED`, or `NEEDS_REVIEW` with the reasons.
5. Process writes the result with a conditional update that only succeeds if the row is still `PENDING`.

## Design highlights

- **Idempotent end to end.** The document ID is a hash of the file, so re-uploads map to the same row; conditional writes mean only one write can move a row out of `PENDING`.
- **Failures vs. review.** Processing errors are retried, then kept in a dead-letter queue for an engineer. Invoices that processed but can't be trusted (missing or low-confidence fields) are marked `NEEDS_REVIEW` for a reviewer, and never retried.
- **Structured JSON logs.** Log events carry `document_id`, plus the SQS `message_id` once a message exists, so a document can be followed across both functions.
- **Infrastructure.** Every resource is defined in Terraform, including Lambda packaging, IAM roles and the SQS trigger.

## Running it

**Prerequisites:** an AWS account and CLI credentials, Terraform, Python 3.12, `make`.

```bash
# Deploy
make build
cd terraform && terraform init && terraform apply

# Unit tests
pip install -r requirements-dev.txt
PYTHONPATH=src/process pytest -v

# Try it with a sample invoice
aws s3 cp invoice.pdf s3://doc-pipeline-uploads-<account-id>/invoice.pdf
aws logs tail /aws/lambda/doc-pipeline-process --since 5m
```

**Not built yet:** an API for uploads (pre-signed URLs) and status lookups, CI, alarms.
