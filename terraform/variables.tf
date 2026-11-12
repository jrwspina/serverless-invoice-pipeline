variable "project" {
  type    = string
  default = "doc-pipeline"
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "application_log_level" {
  type        = string
  default     = "INFO"
  description = "Minimum level of application logs Lambda sends to CloudWatch (JSON log format)."
  validation {
    condition     = contains(["TRACE", "DEBUG", "INFO", "WARN", "ERROR", "FATAL"], var.application_log_level)
    error_message = "Enter a valid log level value from: TRACE, DEBUG, INFO, WARN, ERROR or FATAL."
  }
}
