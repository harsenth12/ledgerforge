
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    Employee,
    Role,
    PayrollRun,
    PayrollItem,
    SalaryStructure,
    Attendance,
)
from app.services.payroll_service import (
    calculate_employee_month,
    summarize_attendance,
)
from app.services.tax_service import calculate_monthly_tds


COMPONENT_MAP = {
    "Basic Salary": "basic",
    "House Rent Allowance": "hra",
    "Conveyance Allowance": "conveyance",
    "Medical Allowance": "medical",
    "Special Allowance": "special_allowance",
}


def load_statutory_rates() -> dict[str, Decimal]:
    path = Path(settings.data_dir) / "statutory_rates.csv"

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return {
            row["parameter"]: Decimal(row["value"])
            for row in csv.DictReader(file)
        }


def create_payroll_run(
    db: Session,
    run_id: str,
    period_start: date,
    period_end: date,
) -> PayrollRun:

    if period_end < period_start:
        raise ValueError("period_end cannot be before period_start")

    if (
        period_start.year != period_end.year
        or period_start.month != period_end.month
    ):
        raise ValueError("Payroll period must be within one calendar month")

    if db.get(PayrollRun, run_id):
        raise ValueError(f"Payroll run {run_id} already exists")

    rates = load_statutory_rates()
    calendar_days = (period_end - period_start).days + 1
    as_of = period_end

    run = PayrollRun(
        run_id=run_id,
        period_start=period_start,
        period_end=period_end,
        status="DRAFT",
    )

    db.add(run)

    try:
        employees = (
            db.query(Employee)
            .filter(Employee.employment_status == "Active")
            .all()
        )

        for employee in employees:

            salary_rows = (
                db.query(SalaryStructure)
                .filter(
                    SalaryStructure.employee_id == employee.employee_id,
                    SalaryStructure.effective_from <= as_of,
                )
                .filter(
                    (SalaryStructure.effective_to.is_(None))
                    | (SalaryStructure.effective_to >= as_of)
                )
                .all()
            )

            earning_rows = [
                row for row in salary_rows
                if row.component_type == "EARNING"
            ]

            if not earning_rows:
                continue

            # Preserve actual salary component amounts.
            components = {
                key: Decimal("0.00")
                for key in COMPONENT_MAP.values()
            }

            for row in earning_rows:
                key = COMPONENT_MAP.get(row.component_name)

                if key is None:
                    raise ValueError(
                        f"Unsupported earning component: "
                        f"{row.component_name} for {employee.employee_id}"
                    )

                components[key] += Decimal(
                    str(row.monthly_amount)
                ).quantize(Decimal("0.01"))

            monthly_fixed_gross = sum(
                components.values(),
                Decimal("0.00"),
            )

            attendance_rows = (
                db.query(Attendance)
                .filter(
                    Attendance.employee_id == employee.employee_id,
                    Attendance.attendance_date >= period_start,
                    Attendance.attendance_date <= period_end,
                )
                .all()
            )

            attendance_data = [
                {
                    "status": row.status,
                    "overtime_hours": str(row.overtime_hours or 0),
                }
                for row in attendance_rows
            ]

            attendance_summary = summarize_attendance(attendance_data)

            role = db.get(Role, employee.role_id)

            overtime_eligible = bool(
                role and role.overtime_eligible == "Y"
            )

            result = calculate_employee_month(
                monthly_fixed_gross=monthly_fixed_gross,
                calendar_days=calendar_days,
                lop_days=attendance_summary["lop_days"],
                overtime_hours=attendance_summary["overtime_hours"],
                overtime_eligible=overtime_eligible,
                variable_pay=Decimal("0"),
                pf_applicable=employee.pf_applicable == "Y",
                esi_applicable=employee.esi_applicable == "Y",
                pf_rate=rates["PF_EMPLOYEE_RATE"],
                pf_ceiling=rates["PF_WAGE_CEILING"],
                esi_rate=rates["ESI_EMPLOYEE_RATE"],
                esi_limit=rates["ESI_WAGE_LIMIT"],
                pt_threshold=rates["PT_GROSS_THRESHOLD"],
                pt_amount=rates["PT_MONTHLY"],
                ot_working_hours=rates["WORKING_HOURS_PER_MONTH"],
                ot_multiplier=rates["OT_MULTIPLIER"],
                ot_cap_hours=rates["OT_MONTHLY_CAP_HOURS"],
            )

            # Use original component amounts from salary structure.
            result.update(components)

            financial_year = (
                f"FY{period_end.year}-{str(period_end.year + 1)[-2:]}"
                if period_end.month >= 4
                else f"FY{period_end.year - 1}-{str(period_end.year)[-2:]}"
            )

            tds = calculate_monthly_tds(
                monthly_fixed_gross * Decimal("12"),
                financial_year,
            )

            total_deductions = result["total_deductions"] + tds
            net_pay = result["gross_pay"] - total_deductions

            db.add(
                PayrollItem(
                    payroll_item_id=f"{run_id}-{employee.employee_id}",
                    run_id=run_id,
                    employee_id=employee.employee_id,
                    basic=components["basic"],
                    hra=components["hra"],
                    conveyance=components["conveyance"],
                    medical=components["medical"],
                    special_allowance=components["special_allowance"],
                    overtime_pay=result["overtime_pay"],
                    variable_pay=result["variable_pay"],
                    gross_pay=result["gross_pay"],
                    pf_employee=result["pf_employee"],
                    esi_employee=result["esi_employee"],
                    professional_tax=result["professional_tax"],
                    tds=tds,
                    other_deductions=Decimal("0.00"),
                    total_deductions=total_deductions,
                    net_pay=net_pay,
                )
            )

        run.status = "CALCULATED"
        db.commit()
        db.refresh(run)

        return run

    except Exception:
        db.rollback()
        raise
