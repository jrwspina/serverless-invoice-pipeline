data "archive_file" "ingest" {
  type        = "zip"
  source_dir  = "${path.module}/../build/ingest"
  output_path = "${path.module}/../dist/ingest.zip"
}

resource "aws_lambda_function" "ingest" {
  function_name    = "${var.project}-ingest"
  filename         = data.archive_file.ingest.output_path
  source_code_hash = data.archive_file.ingest.output_base64sha256
  handler          = "handler.lambda_handler"
  runtime          = "python3.12"
  timeout          = 30
  memory_size      = 256
  role             = aws_iam_role.ingest.arn

  environment {
    variables = {
      TABLE_NAME = aws_dynamodb_table.documents.name
      QUEUE_URL  = aws_sqs_queue.processing_queue.url
      LOG_LEVEL  = var.log_level
    }
  }
}

resource "aws_cloudwatch_log_group" "ingest" {
  name              = "/aws/lambda/${aws_lambda_function.ingest.function_name}"
  retention_in_days = 7
}