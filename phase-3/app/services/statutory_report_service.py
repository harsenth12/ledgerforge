from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PayrollItem, PayrollRun


ZERO = Decimal("0.00")
REPORTABLE_STATUSES = ("PROCESSED", "APPROVED", "PAID")


def _get_payroll_items(
    db: Session,
    start_date: date,
    end_date: date,
):
    if start_date > end_date:
        raise ValueError("start_date cannot be after end_date")

    statement = (
        select(PayrollItem, PayrollRun)
        .join(PayrollRun, PayrollItem.run_id == PayrollRun.run_id)
        .where(
            PayrollRun.period_start >= start_date,
            PayrollRun.period_end <= end_date,
            PayrollRun.status.in_(REPORTABLE_STATUSES),
        )
        .order_by(PayrollRun.period_start, PayrollItem.employee_id)
    )

    return db.execute(statement).all()


def _money(value):
    return Decimal(value or ZERO).quantize(Decimal("0.01"))


def generate_pf_report(db: Session, start_date: date, end_date: date):
    rows = _get_payroll_items(db, start_date, end_date)

    details = []
    employee_total = ZERO
    employer_total = ZERO

    for item, run in rows:
        employee_pf = _money(item.pf_employee)
        employer_pf = _money(item.pf_employer)

        employee_total += employee_pf
        employer_total += employer_pf

        details.append({
            "run_id": run.run_id,
            "employee_id": item.employee_id,
            "period_start": run.period_start,
            "period_end": run.period_end,
            "employee_pf": employee_pf,
            "employer_pf": employer_pf,
            "total_pf": employee_pf + employer_pf,
        })

    return {
        "report": "PF",
        "start_date": start_date,
        "end_date": end_date,
        "employee_count": len({row["employee_id"] for row in details}),
        "record_count": len(details),
        "employee_pf_total": employee_total,
        "employer_pf_total": employer_total,
        "combined_pf_total": employee_total + employer_total,
        "details": details,
    }


def generate_esi_report(db: Session, start_date: date, end_date: date):
    rows = _get_payroll_items(db, start_date, end_date)

    details = []
    employee_total = ZERO
    employer_total = ZERO

    for item, run in rows:
        employee_esi = _money(item.esi_employee)
        employer_esi = _money(item.esi_employer)

        employee_total += employee_esi
        employer_total += employer_esi

        details.append({
            "run_id": run.run_id,
            "employee_id": item.employee_id,
            "period_start": run.period_start,
            "period_end": run.period_end,
            "employee_esi": employee_esi,
            "employer_esi": employer_esi,
            "total_esi": employee_esi + employer_esi,
        })

    return {
        "report": "ESI",
        "start_date": start_date,
        "end_date": end_date,
        "employee_count": len({row["employee_id"] for row in details}),
        "record_count": len(details),
        "employee_esi_total": employee_total,
        "employer_esi_total": employer_total,
        "combined_esi_total": employee_total + employer_total,
        "details": details,
    }


def generate_tds_report(db: Session, start_date: date, end_date: date):
    rows = _get_payroll_items(db, start_date, end_date)

    details = []
    tds_total = ZERO

    for item, run in rows:
        tds_amount = _money(item.tds)
        tds_total += tds_amount

        details.append({
            "run_id": run.run_id,
            "employee_id": item.employee_id,
            "period_start": run.period_start,
            "period_end": run.period_end,
            "tds": tds_amount,
        })

    return {
        "report": "TDS",
        "start_date": start_date,
        "end_date": end_date,
        "employee_count": len({row["employee_id"] for row in details}),
        "record_count": len(details),
        "tds_total": tds_total,
        "details": details,
    }
