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
  depends_on       = [aws_cloudwatch_log_group.ingest]

  logging_config {
    log_format            = "JSON"
    application_log_level = var.application_log_level
    system_log_level      = local.system_log_level
    log_group             = aws_cloudwatch_log_group.ingest.name
  }

  environment {
    variables = {
      TABLE_NAME = aws_dynamodb_table.documents.name
      QUEUE_URL  = aws_sqs_queue.processing_queue.url
    }
  }
}

resource "aws_cloudwatch_log_group" "ingest" {
  name              = "/aws/lambda/${var.project}-ingest"
  retention_in_days = 7
}

data "archive_file" "process" {
  type        = "zip"
  source_dir  = "${path.module}/../build/process"
  output_path = "${path.module}/../dist/process.zip"
}

resource "aws_lambda_function" "process" {
  function_name    = "${var.project}-process"
  filename         = data.archive_file.process.output_path
  source_code_hash = data.archive_file.process.output_base64sha256
  handler          = "handler.lambda_handler"
  runtime          = "python3.12"
  timeout          = local.process_timeout_seconds
  memory_size      = 256
  role             = aws_iam_role.process.arn
  depends_on       = [aws_cloudwatch_log_group.process]

  logging_config {
    log_format            = "JSON"
    application_log_level = var.application_log_level
    system_log_level      = local.system_log_level
    log_group             = aws_cloudwatch_log_group.process.name
  }

  environment {
    variables = {
      TABLE_NAME = aws_dynamodb_table.documents.name
    }
  }
}

resource "aws_cloudwatch_log_group" "process" {
  name              = "/aws/lambda/${var.project}-process"
  retention_in_days = 7
}