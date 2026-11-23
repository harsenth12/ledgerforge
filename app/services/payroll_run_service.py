
import csv
import hashlib
from collections import defaultdict
from datetime import date, datetime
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
from app.services.accounting_service import (
    create_journal_entry,
    post_journal_entry,
    money,
    reverse_journal_entry,
)
from app.services.payroll_service import (
    summarize_attendance,
    calculate_employee_month,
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
        raise ValueError("Period end cannot be before period start")

    if db.get(PayrollRun, run_id):
        raise ValueError(f"Payroll run {run_id} already exists")

    run = PayrollRun(
        run_id=run_id,
        period_start=period_start,
        period_end=period_end,
        status="DRAFT",
    )

    db.add(run)
    db.flush()

    return run


def process_payroll_run(
    db: Session,
    run_id: str,
) -> PayrollRun:

    run = db.get(PayrollRun, run_id)

    if not run:
        raise ValueError(f"Payroll run {run_id} not found")

    if run.status != "DRAFT":
        raise ValueError(
            f"Only DRAFT payroll runs can be processed. Current status: {run.status}"
        )

    rates = load_statutory_rates()
    period_start = run.period_start
    period_end = run.period_end
    calendar_days = (period_end - period_start).days + 1
    as_of = period_end

    try:
        employees = (
            db.query(Employee)
            .filter(Employee.employment_status == "Active")
            .all()
        )

        # Batch-load employee data once per payroll run.
        employee_ids = [employee.employee_id for employee in employees]

        salary_rows_by_employee = defaultdict(list)
        all_salary_rows = (
            db.query(SalaryStructure)
            .filter(
                SalaryStructure.employee_id.in_(employee_ids),
                SalaryStructure.effective_from <= as_of,
            )
            .filter(
                (SalaryStructure.effective_to.is_(None))
                | (SalaryStructure.effective_to >= as_of)
            )
            .all()
        )
        for row in all_salary_rows:
            salary_rows_by_employee[row.employee_id].append(row)

        attendance_rows_by_employee = defaultdict(list)
        all_attendance_rows = (
            db.query(Attendance)
            .filter(
                Attendance.employee_id.in_(employee_ids),
                Attendance.attendance_date >= period_start,
                Attendance.attendance_date <= period_end,
            )
            .all()
        )
        for row in all_attendance_rows:
            attendance_rows_by_employee[row.employee_id].append(row)

        # Tax rules are shared by employees within this payroll period.
        tax_cache = {}

        for employee in employees:

            salary_rows = salary_rows_by_employee[employee.employee_id]

            earning_rows = [
                row for row in salary_rows
                if row.component_type == "EARNING"
            ]

            if not earning_rows:
                continue

            components = {
                key: Decimal("0.00")
                for key in COMPONENT_MAP.values()
            }

            for row in earning_rows:
                key = COMPONENT_MAP.get(row.component_name)

                if key is None:
                    raise ValueError(
                        f"Unsupported earning component: {row.component_name}"
                    )

                components[key] += Decimal(
                    str(row.monthly_amount)
                ).quantize(Decimal("0.01"))

            monthly_fixed_gross = sum(
                components.values(),
                Decimal("0.00"),
            )

            attendance_rows = attendance_rows_by_employee[employee.employee_id]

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

            result.update(components)

            financial_year = (
                f"FY{period_end.year}-{str(period_end.year + 1)[-2:]}"
                if period_end.month >= 4
                else f"FY{period_end.year - 1}-{str(period_end.year)[-2:]}"
            )

            tds = calculate_monthly_tds(
                db=db,
                annual_gross=monthly_fixed_gross * Decimal("12"),
                financial_year=financial_year,
                period_end=period_end,
                cache=tax_cache,
            )

            total_deductions = result["total_deductions"] + tds
            net_pay = result["gross_pay"] - total_deductions

            pf_employer = (
                min(
                    result["basic"],
                    rates["PF_WAGE_CEILING"],
                ) * rates["PF_EMPLOYER_RATE"] / Decimal("100")
                if employee.pf_applicable == "Y"
                else Decimal("0.00")
            ).quantize(Decimal("0.01"))

            esi_employer = (
                result["gross_pay"] * rates["ESI_EMPLOYER_RATE"] / Decimal("100")
                if employee.esi_applicable == "Y"
                else Decimal("0.00")
            ).quantize(Decimal("0.01"))

            db.add(
                PayrollItem(
                    payroll_item_id=(
                        "PI-" + hashlib.sha256(
                            f"{run_id}:{employee.employee_id}".encode("utf-8")
                        ).hexdigest()[:27]
                    ),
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
                    pf_employer=pf_employer,
                    esi_employer=esi_employer,
                    professional_tax=result["professional_tax"],
                    tds=tds,
                    other_deductions=Decimal("0.00"),
                    total_deductions=total_deductions,
                    net_pay=net_pay,
                )
            )

        db.flush()

        items = (
            db.query(PayrollItem)
            .filter(PayrollItem.run_id == run_id)
            .all()
        )

        run.employees_paid = len(items)
        run.total_gross = sum(
            (i.gross_pay for i in items), Decimal("0.00")
        )
        run.total_deductions = sum(
            (i.total_deductions for i in items), Decimal("0.00")
        )
        run.total_net = sum(
            (i.net_pay for i in items), Decimal("0.00")
        )
        run.total_employer_contributions = sum(
            (i.pf_employer + i.esi_employer for i in items),
            Decimal("0.00"),
        )
        run.total_employer_cost = (
            run.total_gross + run.total_employer_contributions
        )

        run.status = "PROCESSED"
        db.flush()

        return run

    except Exception:
        db.rollback()
        raise


def approve_payroll_run(
    db: Session,
    run_id: str,
    approved_by: str,
    idempotency_key: str,
) -> PayrollRun:

    run = db.get(PayrollRun, run_id)

    if not run:
        raise ValueError(f"Payroll run {run_id} not found")

    if run.status == "APPROVED" and run.journal_entry_id:
        if run.idempotency_key == idempotency_key:
            return run
        raise ValueError("Payroll run has already been approved")

    if run.status != "PROCESSED":
        raise ValueError("Only PROCESSED payroll runs can be approved")

    if not idempotency_key:
        raise ValueError("Idempotency key is required")

    if db.query(PayrollRun).filter(
        PayrollRun.idempotency_key == idempotency_key
    ).first():
        raise ValueError("Idempotency key has already been used")

    items = (
        db.query(PayrollItem)
        .filter(PayrollItem.run_id == run_id)
        .all()
    )

    if not items:
        raise ValueError("Cannot approve payroll without payroll items")

    lines = []

    def add_line(account_code, debit, credit, description):
        debit = money(debit)
        credit = money(credit)

        if debit or credit:
            lines.append({
                "account_code": account_code,
                "debit": debit,
                "credit": credit,
                "line_description": description,
            })

    for item in items:
        add_line(
            "5001",
            item.gross_pay - item.overtime_pay - item.variable_pay,
            0,
            "Salary expense",
        )
        add_line("5002", item.overtime_pay, 0, "Overtime expense")
        add_line("5003", item.variable_pay, 0, "Variable pay expense")
        add_line("5004", item.pf_employer, 0, "Employer PF expense")
        add_line("5005", item.esi_employer, 0, "Employer ESI expense")

        add_line("2100", 0, item.net_pay, "Net salaries payable")
        add_line(
            "2110",
            0,
            item.pf_employee + item.pf_employer,
            "PF payable",
        )
        add_line(
            "2120",
            0,
            item.esi_employee + item.esi_employer,
            "ESI payable",
        )
        add_line("2130", 0, item.tds, "TDS payable")
        add_line(
            "2140",
            0,
            item.professional_tax,
            "Professional tax payable",
        )

    financial_year = (
        f"FY{run.period_end.year}-{str(run.period_end.year + 1)[-2:]}"
        if run.period_end.month >= 4
        else f"FY{run.period_end.year - 1}-{str(run.period_end.year)[-2:]}"
    )

    entry = create_journal_entry(
        db,
        entry_date=run.period_end,
        posting_period=run.period_end.strftime("%Y-%m"),
        financial_year=financial_year,
        description=f"Payroll accrual for {run_id}",
        source_type="PAYROLL_RUN",
        source_id=run_id,
        lines=lines,
        created_by=approved_by,
    )

    post_journal_entry(db, entry.entry_id)

    run.journal_entry_id = entry.entry_id
    run.approved_by = approved_by
    run.approved_at = datetime.utcnow()
    run.idempotency_key = idempotency_key
    run.status = "APPROVED"

    db.flush()

    return run


def pay_payroll_run(
    db: Session,
    run_id: str,
    payment_date: date,
    paid_by: str,
) -> PayrollRun:

    run = db.get(PayrollRun, run_id)

    if not run:
        raise ValueError(f"Payroll run {run_id} not found")

    if run.status == "PAID" and run.payment_journal_entry_id:
        return run

    if run.status != "APPROVED":
        raise ValueError("Only APPROVED payroll runs can be paid")

    if not run.journal_entry_id:
        raise ValueError("Payroll accrual journal entry not found")

    if not run.total_net or run.total_net <= 0:
        raise ValueError("Payroll net amount must be greater than zero")

    financial_year = (
        f"FY{payment_date.year}-{str(payment_date.year + 1)[-2:]}"
        if payment_date.month >= 4
        else f"FY{payment_date.year - 1}-{str(payment_date.year)[-2:]}"
    )

    entry = create_journal_entry(
        db,
        entry_date=payment_date,
        posting_period=payment_date.strftime("%Y-%m"),
        financial_year=financial_year,
        description=f"Payroll payment for {run_id}",
        source_type="PAYROLL_PAYMENT",
        source_id=f"PAY-{run_id}",
        lines=[
            {
                "account_code": "2100",
                "debit": money(run.total_net),
                "credit": Decimal("0.00"),
                "line_description": "Settlement of salaries payable",
            },
            {
                "account_code": "1001",
                "debit": Decimal("0.00"),
                "credit": money(run.total_net),
                "line_description": "Payroll bank payment",
            },
        ],
        created_by=paid_by,
    )

    post_journal_entry(db, entry.entry_id)

    run.payment_journal_entry_id = entry.entry_id
    run.paid_at = datetime.utcnow()
    run.status = "PAID"

    db.flush()

    return run


def reverse_payroll_run(
    db: Session,
    run_id: str,
    reversal_date: date,
    reversed_by: str,
) -> PayrollRun:

    run = db.get(PayrollRun, run_id)

    if not run:
        raise ValueError(f"Payroll run {run_id} not found")

    if run.status not in ("APPROVED", "PAID"):
        raise ValueError("Only APPROVED or PAID payroll runs can be reversed")

    if not run.journal_entry_id:
        raise ValueError("Payroll accrual journal entry not found")

    reverse_journal_entry(
        db,
        run.journal_entry_id,
        reversal_date=reversal_date,
        created_by=reversed_by,
    )

    if run.payment_journal_entry_id:
        reverse_journal_entry(
            db,
            run.payment_journal_entry_id,
            reversal_date=reversal_date,
            created_by=reversed_by,
        )

    run.status = "REVERSED"
    db.flush()

    return run

