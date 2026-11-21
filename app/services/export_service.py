import csv
import io
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook


CSV_MEDIA_TYPE = "text/csv"
EXCEL_MEDIA_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


def _safe_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def _safe_spreadsheet_text(value):
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def generate_csv(rows, columns):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(
        output,
        fieldnames=columns,
        extrasaction="ignore",
    )
    writer.writeheader()

    for row in rows:
        writer.writerow({
            column: _safe_spreadsheet_text(_safe_value(row.get(column)))
            for column in columns
        })

    return output.getvalue().encode("utf-8-sig"), CSV_MEDIA_TYPE


def generate_excel(rows, columns, sheet_name="Export"):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = sheet_name[:31]

    worksheet.append(columns)

    for row in rows:
        values = []
        for column in columns:
            value = _safe_value(row.get(column))
            values.append(_safe_spreadsheet_text(value))
        worksheet.append(values)

    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions

    for cells in worksheet.columns:
        column_letter = cells[0].column_letter
        max_length = max(
            (len(str(cell.value)) if cell.value is not None else 0)
            for cell in cells
        )
        worksheet.column_dimensions[column_letter].width = min(
            max(max_length + 2, 12), 40
        )

    output = io.BytesIO()
    workbook.save(output)

    return output.getvalue(), EXCEL_MEDIA_TYPE


def generate_export(rows, columns, file_format, sheet_name="Export"):
    normalized_format = file_format.lower()

    if normalized_format == "csv":
        return generate_csv(rows, columns)

    if normalized_format in {"xlsx", "excel"}:
        return generate_excel(rows, columns, sheet_name)

    raise ValueError("Unsupported export format. Use csv or xlsx.")
