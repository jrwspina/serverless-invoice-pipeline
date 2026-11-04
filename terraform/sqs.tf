resource "aws_sqs_queue" "processing_queue" {
  name                       = "${var.project}-processing-queue"
  visibility_timeout_seconds = local.process_timeout_seconds * 6

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.processing_queue_dlq.arn,
    maxReceiveCount     = 3
  })
}

resource "aws_sqs_queue" "processing_queue_dlq" {
  name                      = "${var.project}-processing-deadletter-queue"
  message_retention_seconds = 1209600
}

resource "aws_sqs_queue_redrive_allow_policy" "processing_queue_dlq_redrive_allow_policy" {
  queue_url = aws_sqs_queue.processing_queue_dlq.url

  redrive_allow_policy = jsonencode({
    redrivePermission = "byQueue",
    sourceQueueArns   = [aws_sqs_queue.processing_queue.arn]
  })
}

resource "aws_lambda_event_source_mapping" "process" {
  event_source_arn        = aws_sqs_queue.processing_queue.arn
  function_name           = aws_lambda_function.process.function_name
  function_response_types = ["ReportBatchItemFailures"]
  batch_size              = 5 # fixed batch size since average processing time is unknown atm
}