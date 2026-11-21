import csv
import io
from datetime import date
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from app.services.export_service import (
    CSV_MEDIA_TYPE,
    EXCEL_MEDIA_TYPE,
    generate_csv,
    generate_excel,
    generate_export,
)


def test_generate_csv_formats_dates_and_decimals():
    rows = [
        {
            "name": "Test Employee",
            "joining_date": date(2026, 4, 1),
            "salary": Decimal("25000.50"),
        }
    ]
    columns = ["name", "joining_date", "salary"]

    content, media_type = generate_csv(rows, columns)

    assert media_type == CSV_MEDIA_TYPE

    decoded = content.decode("utf-8-sig")
    data = list(csv.DictReader(io.StringIO(decoded)))

    assert data[0]["name"] == "Test Employee"
    assert data[0]["joining_date"] == "2026-04-01"
    assert data[0]["salary"] == "25000.50"


def test_generate_csv_protects_formula_values():
    rows = [
        {"value": "=SUM(A1:A2)"},
        {"value": "+123"},
        {"value": "-123"},
        {"value": "@formula"},
    ]

    content, _ = generate_csv(rows, ["value"])
    decoded = content.decode("utf-8-sig")

    assert "'=SUM(A1:A2)" in decoded
    assert "'+123" in decoded
    assert "'-123" in decoded
    assert "'@formula" in decoded


def test_generate_excel_creates_valid_workbook():
    rows = [
        {
            "name": "Test Employee",
            "joining_date": date(2026, 4, 1),
            "salary": Decimal("25000.50"),
        }
    ]
    columns = ["name", "joining_date", "salary"]

    content, media_type = generate_excel(rows, columns, "Employees")

    assert media_type == EXCEL_MEDIA_TYPE

    workbook = load_workbook(io.BytesIO(content))
    worksheet = workbook.active

    assert worksheet.title == "Employees"
    assert worksheet.freeze_panes == "A2"
    assert worksheet["A1"].value == "name"
    assert worksheet["A2"].value == "Test Employee"
    assert worksheet["B2"].value == "2026-04-01"
    assert worksheet["C2"].value == "25000.50"


def test_generate_excel_protects_formula_values():
    content, _ = generate_excel(
        [{"value": "=1+1"}],
        ["value"],
    )

    workbook = load_workbook(io.BytesIO(content))
    assert workbook.active["A2"].value == "'=1+1"


def test_generate_export_rejects_unsupported_format():
    with pytest.raises(ValueError, match="Unsupported export format"):
        generate_export([], ["name"], "pdf")
