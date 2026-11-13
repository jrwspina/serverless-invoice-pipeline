from datetime import date
from decimal import Decimal

FIELD_TYPES = {
    "vendor_name": "VENDOR_NAME",
    "invoice_id": "INVOICE_RECEIPT_ID",
    "invoice_date": "INVOICE_RECEIPT_DATE",
    "due_date": "DUE_DATE",
    "subtotal": "SUBTOTAL",
    "tax": "TAX",
    "total": "TOTAL",
}

FIELD_KINDS = {
    "vendor_name": "text",
    "invoice_id": "text",
    "invoice_date": "date",
    "due_date": "date",
    "subtotal": "money",
    "tax": "money",
    "total": "money",
}

REQUIRED_FIELDS = {"vendor_name", "invoice_id", "invoice_date", "total"}

CONFIDENCE_THRESHOLD = 90


def _index_summary_fields(response):
    """map each textract type to (value_text, confidence)."""

    summary_fields = response["ExpenseDocuments"][0]["SummaryFields"]

    index = {}

    for entry in summary_fields:
        textract_type = entry["Type"]["Text"]
        value_text = entry["ValueDetection"]["Text"]
        confidence = min(
            entry["Type"]["Confidence"], entry["ValueDetection"]["Confidence"]
        )

        if textract_type not in index:
            index[textract_type] = (value_text, confidence)

    return index


def _convert(kind, text):
    target_type = FIELD_KINDS[kind]

    if target_type == "money":
        return Decimal(text)
    elif target_type == "date":
        return str(date.fromisoformat(text))

    return text


def parse_invoice(response):
    if not response["ExpenseDocuments"]:
        reason = {
            "field": None,
            "textract_field": None,
            "reason": "no_expense_documents",
            "confidence": None,
        }
        return {
            "fields": {},
            "status": "NEEDS_REVIEW",
            "review_reasons": [reason],
            "dropped_fields": [],
        }

    index = _index_summary_fields(response)
    fields, review_reasons, dropped_fields = {}, [], []

    for field_name, textract_type in FIELD_TYPES.items():
        if textract_type not in index:
            if field_name in REQUIRED_FIELDS:
                reason = {
                    "field": field_name,
                    "textract_field": textract_type,
                    "reason": "missing_required_field",
                    "confidence": None,
                }
                review_reasons.append(reason)
            continue

        raw_value, confidence = index[textract_type]

        if confidence < CONFIDENCE_THRESHOLD:
            if field_name in REQUIRED_FIELDS:
                reason = {
                    "field": field_name,
                    "textract_field": textract_type,
                    "reason": "low_confidence",
                    "confidence": Decimal(str(confidence)),
                }
                review_reasons.append(reason)
            else:
                dropped_fields.append(
                    {
                        "field": field_name,
                        "textract_field": textract_type,
                        "confidence": confidence,
                    }
                )
                continue

        fields[field_name] = _convert(field_name, raw_value)

    status = "NEEDS_REVIEW" if review_reasons else "PROCESSED"

    result = {
        "fields": fields,
        "status": status,
        "review_reasons": review_reasons,
        "dropped_fields": dropped_fields,
    }

    return result
