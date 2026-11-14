import csv
from decimal import Decimal
from pathlib import Path

from app.config import settings


def load_tax_parameters() -> dict[str, Decimal]:
    path = Path(settings.data_dir) / "tax_parameters.csv"

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file)

        return {
            row["parameter"]: Decimal(row["value"])
            for row in rows
        }


def load_tax_slabs(financial_year: str, regime: str = "NEW") -> list[dict]:
    path = Path(settings.data_dir) / "tax_slabs.csv"

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file)

        slabs = [
            {
                "income_from": Decimal(row["income_from"]),
                "income_to": (
                    Decimal(row["income_to"])
                    if row["income_to"]
                    else None
                ),
                "rate_percent": Decimal(row["rate_percent"]),
            }
            for row in rows
            if row["financial_year"] == financial_year
            and row["regime"] == regime
        ]

    if not slabs:
        raise ValueError(f"No tax slabs found for {financial_year} ({regime})")

    return slabs
def calculate_monthly_tds(
    annual_gross: Decimal,
    financial_year: str,
    regime: str = "NEW",
) -> Decimal:
    from app.services.payroll_service import calculate_income_tax

    parameters = load_tax_parameters()
    slabs = load_tax_slabs(financial_year, regime)

    annual_tax = calculate_income_tax(
        annual_taxable_income=annual_gross,
        slabs=slabs,
        standard_deduction=parameters["standard_deduction"],
        rebate_threshold=parameters["rebate_threshold_taxable"],
        cess_percent=parameters["health_education_cess_percent"],
    )

    return (annual_tax / Decimal("12")).quantize(Decimal("0.01"))