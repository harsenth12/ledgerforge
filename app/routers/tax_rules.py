from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_role
from app.database import get_db
from app.models import TaxParameter, TaxSlab

router = APIRouter(prefix="/tax-rules", tags=["tax-rules"])

admin_only = [Depends(require_role("ADMIN"))]


class TaxSlabCreate(BaseModel):
    slab_id: str = Field(min_length=1, max_length=30)
    regime: Literal["NEW", "OLD"]
    financial_year: str = Field(min_length=8, max_length=10)
    income_from: Decimal = Field(ge=0)
    income_to: Decimal | None = Field(default=None, gt=0)
    rate_percent: Decimal = Field(ge=0, le=100)
    effective_from: date
    note: str | None = Field(default=None, max_length=300)


class TaxParameterUpdate(BaseModel):
    parameter: Literal[
        "standard_deduction",
        "rebate_threshold_taxable",
        "health_education_cess_percent",
    ]
    value: Decimal = Field(ge=0)
    financial_year: str = Field(min_length=8, max_length=10)
    regime: Literal["ALL", "NEW", "OLD"] = "ALL"
    effective_from: date
    note: str | None = Field(default=None, max_length=300)


@router.get("/slabs")
def get_tax_slabs(
    financial_year: str | None = None,
    regime: str | None = Query(default=None, pattern="^(NEW|OLD)$"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    statement = select(TaxSlab).order_by(
        TaxSlab.financial_year,
        TaxSlab.regime,
        TaxSlab.effective_from,
        TaxSlab.income_from,
    )

    if financial_year:
        statement = statement.where(
            TaxSlab.financial_year == financial_year
        )
    if regime:
        statement = statement.where(TaxSlab.regime == regime)

    return db.scalars(statement.offset(skip).limit(limit)).all()


@router.get("/parameters")
def get_tax_parameters(
    financial_year: str | None = None,
    regime: str | None = Query(default=None, pattern="^(ALL|NEW|OLD)$"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    statement = select(TaxParameter).order_by(
        TaxParameter.financial_year,
        TaxParameter.regime,
        TaxParameter.parameter,
        TaxParameter.effective_from,
    )

    if financial_year:
        statement = statement.where(
            TaxParameter.financial_year == financial_year
        )
    if regime:
        statement = statement.where(TaxParameter.regime == regime)

    return db.scalars(statement.offset(skip).limit(limit)).all()


@router.post("/slabs", status_code=201, dependencies=admin_only)
def create_tax_slab(
    payload: TaxSlabCreate,
    db: Session = Depends(get_db),
):
    if payload.income_to is not None and payload.income_to <= payload.income_from:
        raise HTTPException(422, "income_to must exceed income_from")

    if db.get(TaxSlab, payload.slab_id):
        raise HTTPException(409, "slab_id already exists")

    existing = db.scalars(
        select(TaxSlab).where(
            TaxSlab.financial_year == payload.financial_year,
            TaxSlab.regime == payload.regime,
            TaxSlab.effective_from == payload.effective_from,
            TaxSlab.income_from == payload.income_from,
        )
    ).first()

    if existing:
        raise HTTPException(409, "A slab already exists for this effective period and income range")

    slab = TaxSlab(**payload.model_dump(), effective_to=None)
    db.add(slab)
    db.commit()
    db.refresh(slab)
    return slab


@router.put("/parameters", status_code=201, dependencies=admin_only)
def update_tax_parameter(
    payload: TaxParameterUpdate,
    db: Session = Depends(get_db),
):
    existing = db.scalars(
        select(TaxParameter).where(
            TaxParameter.parameter == payload.parameter,
            TaxParameter.financial_year == payload.financial_year,
            TaxParameter.regime == payload.regime,
            TaxParameter.effective_to.is_(None),
        )
    ).all()

    if any(row.effective_from >= payload.effective_from for row in existing):
        raise HTTPException(
            409,
            "A rule already exists on or after this effective date",
        )

    for row in existing:
        row.effective_to = payload.effective_from - timedelta(days=1)

    parameter_id = (
        f"TP-{payload.financial_year}-{payload.regime}-"
        f"{payload.parameter}-{payload.effective_from:%Y%m%d}"
    )[:30]

    if db.get(TaxParameter, parameter_id):
        raise HTTPException(409, "Parameter version already exists")

    parameter = TaxParameter(
        parameter_id=parameter_id,
        **payload.model_dump(),
        effective_to=None,
    )
    db.add(parameter)
    db.commit()
    db.refresh(parameter)
    return parameter

class TaxSlabBand(BaseModel):
    income_from: Decimal = Field(ge=0)
    income_to: Decimal | None = Field(default=None, gt=0)
    rate_percent: Decimal = Field(ge=0, le=100)


class TaxSlabScheduleCreate(BaseModel):
    regime: Literal["NEW", "OLD"]
    financial_year: str = Field(min_length=8, max_length=10)
    effective_from: date
    slabs: list[TaxSlabBand] = Field(min_length=1)
    note: str | None = Field(default=None, max_length=300)

@router.put("/slabs/schedule", status_code=201, dependencies=admin_only)
def update_tax_slab_schedule(
    payload: TaxSlabScheduleCreate,
    db: Session = Depends(get_db),
):
    bands = sorted(payload.slabs, key=lambda item: item.income_from)

    # First slab must start at zero.
    if bands[0].income_from != Decimal("0"):
        raise HTTPException(422, "First slab must start at zero")

    # Validate continuous, non-overlapping income ranges.
    for index, band in enumerate(bands):
        if band.income_to is not None and band.income_to <= band.income_from:
            raise HTTPException(422, "income_to must exceed income_from")

        if index < len(bands) - 1:
            next_band = bands[index + 1]

            if band.income_to is None:
                raise HTTPException(422, "Only the final slab can have no upper limit")

            if band.income_to != next_band.income_from:
                raise HTTPException(422, "Slab ranges must be continuous without gaps or overlaps")

        elif band.income_to is not None:
            raise HTTPException(422, "Final slab must have no upper limit")

    existing = db.scalars(
        select(TaxSlab).where(
            TaxSlab.financial_year == payload.financial_year,
            TaxSlab.regime == payload.regime,
        )
    ).all()

    if any(row.effective_from >= payload.effective_from for row in existing):
        raise HTTPException(409, "A schedule already exists on or after this effective date")

    latest_effective = max(
        (row.effective_from for row in existing),
        default=None,
    )

    previous_version = [
        row for row in existing
        if row.effective_from == latest_effective
    ]

    if any(row.effective_to is not None for row in previous_version):
        raise HTTPException(409, "Latest schedule is already closed")

    try:
        # Close the previous schedule without changing its historical rates.
        for row in previous_version:
            row.effective_to = payload.effective_from - timedelta(days=1)

        new_slabs = []

        for index, band in enumerate(bands, start=1):
            slab = TaxSlab(
                slab_id=(
                    f"TS-{payload.regime}-"
                    f"{payload.financial_year.replace('-', '')}-"
                    f"{payload.effective_from:%Y%m%d}-{index:02d}"
                ),
                regime=payload.regime,
                financial_year=payload.financial_year,
                income_from=band.income_from,
                income_to=band.income_to,
                rate_percent=band.rate_percent,
                effective_from=payload.effective_from,
                effective_to=None,
                note=payload.note,
            )
            db.add(slab)
            new_slabs.append(slab)

        db.commit()

        return {
            "message": "Tax slab schedule updated successfully",
            "financial_year": payload.financial_year,
            "regime": payload.regime,
            "effective_from": payload.effective_from,
            "slab_count": len(new_slabs),
            "slabs": new_slabs,
        }

    except Exception:
        db.rollback()
        raise HTTPException(409, "Unable to save tax slab schedule")

