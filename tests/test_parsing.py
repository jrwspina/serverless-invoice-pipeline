import json

from decimal import Decimal
from pathlib import Path

import pytest

from parsing import parse_invoice


@pytest.fixture
def textract_successful_response():
    file_path = (
        Path(__file__).parent / "fixtures" / "analyze_expense_sample_invoice.json"
    )

    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _summary_field(response, textract_type):
    """return the SummaryFields entry with this type (dict itself so tests can edit it)"""

    for entry in response["ExpenseDocuments"][0]["SummaryFields"]:
        if textract_type == entry["Type"]["Text"]:
            return entry

    raise ValueError(f"{textract_type} not in fixture")


def test_successfully_processed_invoice_with_all_fields(textract_successful_response):
    result = parse_invoice(textract_successful_response)

    assert result["fields"] == {
        "vendor_name": "Lumen Office Supplies Ltd.",
        "invoice_id": "INV-2026-0042",
        "invoice_date": "2026-10-01",
        "due_date": "2026-10-31",
        "subtotal": Decimal("162.80"),
        "tax": Decimal("16.28"),
        "total": Decimal("179.08"),
    }

    assert result["status"] == "PROCESSED"
    assert result["review_reasons"] == []
    assert result["dropped_fields"] == []


def test_missing_total_needs_review(
    textract_successful_response,
):
    total_entry = _summary_field(textract_successful_response, "TOTAL")
    textract_successful_response["ExpenseDocuments"][0]["SummaryFields"].remove(
        total_entry
    )

    result = parse_invoice(textract_successful_response)

    assert result["status"] == "NEEDS_REVIEW"
    assert "total" not in result["fields"]
    assert result["review_reasons"] == [
        {
            "field": "total",
            "textract_field": "TOTAL",
            "reason": "missing_required_field",
            "confidence": None,
        }
    ]
    assert result["dropped_fields"] == []


def test_low_confidence_total_is_stored_and_flagged(
    textract_successful_response,
):
    total_entry = _summary_field(textract_successful_response, "TOTAL")
    total_entry["ValueDetection"]["Confidence"] = 49.9

    result = parse_invoice(textract_successful_response)

    assert result["status"] == "NEEDS_REVIEW"
    assert result["fields"]["total"] == Decimal("179.08")
    assert result["review_reasons"] == [
        {
            "field": "total",
            "textract_field": "TOTAL",
            "reason": "low_confidence",
            "confidence": Decimal("49.9"),
        }
    ]
    assert result["dropped_fields"] == []


def test_low_confidence_optional_field_drops_field(textract_successful_response):
    entry = _summary_field(textract_successful_response, "DUE_DATE")
    entry["ValueDetection"]["Confidence"] = 49.9

    result = parse_invoice(textract_successful_response)

    assert result["status"] == "PROCESSED"
    assert "due_date" not in result["fields"]
    assert result["review_reasons"] == []

    assert result["dropped_fields"] == [
        {
            "field": "due_date",
            "textract_field": "DUE_DATE",
            "confidence": 49.9,
        }
    ]


def test_empty_expense_documents(textract_successful_response):
    textract_successful_response["ExpenseDocuments"] = []

    result = parse_invoice(textract_successful_response)

    assert result["status"] == "NEEDS_REVIEW"
    assert result["fields"] == {}
    assert result["review_reasons"] == [
        {
            "field": None,
            "textract_field": None,
            "reason": "no_expense_documents",
            "confidence": None,
        }
    ]
    assert result["dropped_fields"] == []
