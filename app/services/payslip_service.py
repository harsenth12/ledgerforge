
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from pathlib import Path
from datetime import date

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from sqlalchemy.orm import Session

from app.models import Employee, SalaryStructure


def register_payslip_fonts():
    """Register portable fonts for Windows and Linux."""
    font_paths = [
        (
            Path(r"C:\Windows\Fonts\arial.ttf"),
            Path(r"C:\Windows\Fonts\arialbd.ttf"),
        ),
        (
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ),
    ]

    for regular_path, bold_path in font_paths:
        if regular_path.is_file() and bold_path.is_file():
            pdfmetrics.registerFont(
                TTFont("Payslip-Regular", str(regular_path))
            )
            pdfmetrics.registerFont(
                TTFont("Payslip-Bold", str(bold_path))
            )
            return

    raise RuntimeError(
        "Payslip fonts not found. Install Arial or DejaVu Sans."
    )


register_payslip_fonts()


def money(value) -> Decimal:
    """Round a monetary value to two decimal places."""
    return Decimal(str(value or 0)).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )


def format_inr(value) -> str:
    """Format a number using Indian comma grouping."""
    amount = money(value)
    sign = "-" if amount < 0 else ""
    whole, decimal_part = f"{abs(amount):.2f}".split(".")

    if len(whole) > 3:
        last_three = whole[-3:]
        remaining = whole[:-3]
        groups = []

        while remaining:
            groups.insert(0, remaining[-2:])
            remaining = remaining[:-2]

        whole = ",".join(groups + [last_three])

    return f"{sign}\u20B9{whole}.{decimal_part}"


def generate_payslip_pdf(data: dict) -> bytes:
    """Generate a PDF payslip from payroll figures."""
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )

    styles = getSampleStyleSheet()

    styles["Normal"].fontName = "Payslip-Regular"
    styles["Title"].fontName = "Payslip-Bold"
    styles["Heading2"].fontName = "Payslip-Bold"

    styles.add(
        ParagraphStyle(
            name="PayslipNetPay",
            parent=styles["Heading1"],
            fontName="Payslip-Bold",
            fontSize=20,
            textColor=colors.HexColor("#166534"),
            alignment=1,
        )
    )

    story = [
        Paragraph("ZENITH NOVA TECHNOLOGIES", styles["Title"]),
        Paragraph("EMPLOYEE PAYSLIP", styles["Heading2"]),
        Spacer(1, 6 * mm),
        Paragraph(
            f"Employee: {data['employee_name']} ({data['employee_id']})",
            styles["Normal"],
        ),
        Paragraph(
            f"Pay period: {data['period_start']} to {data['period_end']}",
            styles["Normal"],
        ),
        Spacer(1, 8 * mm),
    ]

    sections = [
        (
            "EARNINGS",
            [
                ("Basic Salary", "basic"),
                ("House Rent Allowance", "hra"),
                ("Conveyance", "conveyance"),
                ("Medical Allowance", "medical"),
                ("Special Allowance", "special_allowance"),
                ("Overtime Pay", "overtime_pay"),
                ("Variable Pay", "variable_pay"),
                ("GROSS PAY", "gross_pay"),
            ],
        ),
        (
            "DEDUCTIONS",
            [
                ("Employee PF", "pf_employee"),
                ("Employee ESI", "esi_employee"),
                ("Professional Tax", "professional_tax"),
                ("TDS", "tds"),
                ("Other Deductions", "other_deductions"),
                ("TOTAL DEDUCTIONS", "total_deductions"),
            ],
        ),
    ]

    for heading, fields in sections:
        rows = [[heading, "AMOUNT"]]
        rows.extend(
            [[label, format_inr(data[key])] for label, key in fields]
        )

        table = Table(rows, colWidths=[100 * mm, 55 * mm])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F2937")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Payslip-Bold"),
                    ("FONTNAME", (0, 1), (-1, -1), "Payslip-Regular"),
                    ("FONTNAME", (0, -1), (-1, -1), "Payslip-Bold"),
                    ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
                    ("PADDING", (0, 0), (-1, -1), 7),
                ]
            )
        )
        story.extend([table, Spacer(1, 6 * mm)])

    story.append(
        Paragraph(
            f"NET PAY: {format_inr(data['net_pay'])}",
            styles["PayslipNetPay"],
        )
    )

    doc.build(story)
    return buffer.getvalue()
