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
