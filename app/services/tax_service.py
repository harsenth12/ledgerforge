
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import TaxParameter, TaxSlab
from app.services.payroll_service import calculate_income_tax


def load_tax_parameters(
    db: Session,
    financial_year: str,
    period_end: date,
    regime: str = "NEW",
) -> dict[str, Decimal]:
    statement = (
        select(TaxParameter)
        .where(
            TaxParameter.financial_year == financial_year,
            TaxParameter.regime.in_([regime, "ALL"]),
            TaxParameter.effective_from <= period_end,
            (
                TaxParameter.effective_to.is_(None)
                | (TaxParameter.effective_to >= period_end)
            ),
        )
        .order_by(TaxParameter.effective_from.desc())
    )

    rows = db.scalars(statement).all()
    parameters = {}

    for row in rows:
        parameters.setdefault(row.parameter, row.value)

    required = {
        "standard_deduction",
        "rebate_threshold_taxable",
        "health_education_cess_percent",
    }
    missing = required - parameters.keys()

    if missing:
        raise ValueError(
            f"Missing tax parameters for {financial_year}: {sorted(missing)}"
        )

    return parameters


def load_tax_slabs(
    db: Session,
    financial_year: str,
    period_end: date,
    regime: str = "NEW",
) -> list[dict]:
    statement = (
        select(TaxSlab)
        .where(
            TaxSlab.financial_year == financial_year,
            TaxSlab.regime == regime,
            TaxSlab.effective_from <= period_end,
            (
                TaxSlab.effective_to.is_(None)
                | (TaxSlab.effective_to >= period_end)
            ),
        )
        .order_by(TaxSlab.income_from)
    )

    rows = db.scalars(statement).all()

    if not rows:
        raise ValueError(
            f"No tax slabs found for {financial_year} ({regime}) "
            f"on {period_end}"
        )

    return [
        {
            "income_from": row.income_from,
            "income_to": row.income_to,
            "rate_percent": row.rate_percent,
        }
        for row in rows
    ]


def calculate_monthly_tds(
    db: Session,
    annual_gross: Decimal,
    financial_year: str,
    period_end: date,
    regime: str = "NEW",
    cache: dict | None = None,
) -> Decimal:
    cache_key = (financial_year, period_end, regime)

    if cache is not None and cache_key in cache:
        parameters, slabs = cache[cache_key]
    else:
        parameters = load_tax_parameters(
            db, financial_year, period_end, regime
        )
        slabs = load_tax_slabs(
            db, financial_year, period_end, regime
        )

        if cache is not None:
            cache[cache_key] = (parameters, slabs)

    annual_tax = calculate_income_tax(
        annual_taxable_income=annual_gross,
        slabs=slabs,
        standard_deduction=parameters["standard_deduction"],
        rebate_threshold=parameters["rebate_threshold_taxable"],
        cess_percent=parameters["health_education_cess_percent"],
    )

    return (annual_tax / Decimal("12")).quantize(Decimal("0.01"))
