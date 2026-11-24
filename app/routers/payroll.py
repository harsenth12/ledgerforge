import logging
from datetime import date
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from zipfile import ZipFile, ZIP_DEFLATED
from app.database import get_db
from app.models import (
    Employee,
    PayrollRun,
    PayrollItem,
    Department,
    Role,
)
from app.auth import require_owner_or_hr
from app.celery_app import celery_app

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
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

from app.services.payroll_run_service import (
    create_payroll_run,
    process_payroll_run,
    approve_payroll_run,
    pay_payroll_run,
    reverse_payroll_run,
)

from app.services.export_service import generate_export

from app.services.statutory_report_service import (
    generate_pf_report,
    generate_esi_report,
    generate_tds_report,
)


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/payroll", tags=["payroll"])


# --------------------------------------------------
# REQUEST SCHEMAS
# --------------------------------------------------

class PayrollRunCreate(BaseModel):
    run_id: str
    period_start: date
    period_end: date


class PayrollApproval(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=100)


class PayrollPayment(BaseModel):
    payment_date: date


class PayrollReversal(BaseModel):
    reversal_date: date


class BulkPayrollRequest(BaseModel):
    start_month: str = Field(
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$"
    )
    months: int = Field(default=18, ge=1, le=36)


# --------------------------------------------------
# CREATE PAYROLL RUN
# --------------------------------------------------

@router.post("/runs")
def create_run(
    payload: PayrollRunCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        run = create_payroll_run(db, **payload.model_dump())
        db.commit()
        db.refresh(run)
        return run

    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    except Exception:
        db.rollback()
        logger.exception("Failed to create payroll run")
        raise HTTPException(
            status_code=500,
            detail="Unable to create payroll run.",
        )


# --------------------------------------------------
# PROCESS INDIVIDUAL PAYROLL RUN
# --------------------------------------------------

@router.get("/runs/{run_id}")
def get_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    run = db.get(PayrollRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found")

    return {
        "run_id": run.run_id,
        "status": run.status,
        "period_start": run.period_start,
        "period_end": run.period_end,
        "employees_paid": run.employees_paid,
        "total_gross": run.total_gross,
        "total_deductions": run.total_deductions,
        "total_net": run.total_net,
        "total_employer_cost": run.total_employer_cost,
    }


@router.post("/runs/{run_id}/process")
def process_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        run = process_payroll_run(db, run_id)
        db.commit()
        db.refresh(run)
        return run

    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    except Exception:
        db.rollback()
        logger.exception("Failed to process payroll run: %s", run_id)
        raise HTTPException(
            status_code=500,
            detail="Unable to process payroll run.",
        )


# --------------------------------------------------
# APPROVE PAYROLL RUN
# --------------------------------------------------

@router.post("/runs/{run_id}/approve")
def approve_run(
    run_id: str,
    payload: PayrollApproval,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        employee_id = current_user.get("employee_id")

        if not employee_id:
            raise HTTPException(
                status_code=403,
                detail="Your account is not linked to an employee.",
            )

        run = approve_payroll_run(
            db,
            run_id,
            approved_by=employee_id,
            idempotency_key=payload.idempotency_key,
        )

        db.commit()
        db.refresh(run)
        return run

    except HTTPException:
        db.rollback()
        raise

    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    except Exception:
        db.rollback()
        logger.exception("Failed to approve payroll run: %s", run_id)
        raise HTTPException(
            status_code=500,
            detail="Unable to approve payroll run.",
        )


# --------------------------------------------------
# PAY PAYROLL RUN
# --------------------------------------------------

@router.post("/runs/{run_id}/pay")
def pay_run(
    run_id: str,
    payload: PayrollPayment,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        employee_id = current_user.get("employee_id")

        if not employee_id:
            raise HTTPException(
                status_code=403,
                detail="Your account is not linked to an employee.",
            )

        run = pay_payroll_run(
            db,
            run_id,
            payment_date=payload.payment_date,
            paid_by=current_user["user_id"],
        )

        db.commit()
        db.refresh(run)
        return run

    except HTTPException:
        db.rollback()
        raise

    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    except Exception:
        db.rollback()
        logger.exception("Failed to pay payroll run: %s", run_id)
        raise HTTPException(
            status_code=500,
            detail="Unable to pay payroll run.",
        )


# --------------------------------------------------
# REVERSE PAYROLL RUN
# --------------------------------------------------

@router.post("/runs/{run_id}/reverse")
def reverse_run(
    run_id: str,
    payload: PayrollReversal,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        employee_id = current_user.get("employee_id")

        if not employee_id:
            raise HTTPException(
                status_code=403,
                detail="Your account is not linked to an employee.",
            )

        run = reverse_payroll_run(
            db,
            run_id,
            reversal_date=payload.reversal_date,
            reversed_by=current_user["user_id"],
        )

        db.commit()
        db.refresh(run)
        return run

    except HTTPException:
        db.rollback()
        raise

    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    except Exception:
        db.rollback()
        logger.exception("Failed to reverse payroll run: %s", run_id)
        raise HTTPException(
            status_code=500,
            detail="Unable to reverse payroll run.",
        )


# --------------------------------------------------
# STATUTORY REPORTS
# --------------------------------------------------

@router.get("/reports/pf")
def pf_report(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        return generate_pf_report(db, start_date, end_date)

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/reports/esi")
def esi_report(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        return generate_esi_report(db, start_date, end_date)

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/reports/tds")
def tds_report(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        return generate_tds_report(db, start_date, end_date)

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --------------------------------------------------
# BACKGROUND BULK PAYROLL PROCESSING
# --------------------------------------------------


@router.post(
    "/bulk",
    status_code=status.HTTP_202_ACCEPTED,
)
def start_bulk_payroll(
    payload: BulkPayrollRequest,
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        task = celery_app.send_task(
            "payroll.process_bulk",
            kwargs={
                "start_month": payload.start_month,
                "months": payload.months,
            },
        )

        logger.info(
            "Bulk payroll task queued. Task ID: %s, Start: %s, Months: %s",
            task.id,
            payload.start_month,
            payload.months,
        )

        return {
            "task_id": task.id,
            "status": "QUEUED",
            "message": "Bulk payroll processing has been queued.",
        }

    except Exception:
        logger.exception("Failed to publish bulk payroll task")

        raise HTTPException(
            status_code=503,
            detail="Unable to queue payroll job. Check application logs.",
        )


# --------------------------------------------------
# BACKGROUND PAYROLL PROGRESS
# --------------------------------------------------

@router.get("/bulk/{task_id}")
def get_bulk_payroll_status(
    task_id: str,
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        task = celery_app.AsyncResult(task_id)

        response = {
            "task_id": task_id,
            "state": task.state,
        }

        if task.state == "PROGRESS":
            response["progress"] = task.info

        elif task.state == "SUCCESS":
            response["result"] = task.result

        elif task.state == "FAILURE":
            response["error"] = str(task.info)

        elif task.state == "PENDING":
            response["message"] = (
                "Job is queued or its status is not available."
            )

        return response

    except Exception:
        logger.exception(
            "Failed to retrieve bulk payroll task status: %s",
            task_id,
        )
        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve payroll task status.",
        )
# --------------------------------------------------
# PAYROLL EXPORTS
# --------------------------------------------------

PAYROLL_RUN_EXPORT_COLUMNS = [
    "run_id",
    "period_start",
    "period_end",
    "pay_date",
    "status",
    "employees_paid",
    "total_gross",
    "total_deductions",
    "total_net",
    "total_employer_contributions",
    "total_employer_cost",
    "approved_at",
    "paid_at",
    "created_at",
]

PAYROLL_ITEM_EXPORT_COLUMNS = [
    "payroll_item_id",
    "run_id",
    "employee_id",
    "employee_name",
    "work_email",
    "period_start",
    "period_end",
    "department_id",
    "role_id",
    "calendar_days",
    "days_employed",
    "lop_days",
    "payable_days",
    "monthly_fixed_gross",
    "earned_fixed_pay",
    "overtime_hours_paid",
    "variable_pay_type",
    "basic",
    "hra",
    "conveyance",
    "medical",
    "special_allowance",
    "overtime_pay",
    "variable_pay",
    "gross_pay",
    "pf_employee",
    "esi_employee",
    "pf_employer",
    "esi_employer",
    "professional_tax",
    "tds",
    "other_deductions",
    "total_deductions",
    "net_pay",
    "employer_cost",
]


@router.get("/runs/export")
def export_payroll_runs(
    format: str = Query(default="csv"),
    run_status: str | None = Query(default=None, alias="status"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    file_format = format.lower()

    if file_format not in {"csv", "xlsx"}:
        raise HTTPException(
            status_code=400,
            detail="Unsupported export format. Use csv or xlsx.",
        )

    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail="start_date cannot be after end_date.",
        )

    query = db.query(PayrollRun)

    if run_status:
        query = query.filter(PayrollRun.status == run_status.upper())

    if start_date:
        query = query.filter(PayrollRun.period_start >= start_date)

    if end_date:
        query = query.filter(PayrollRun.period_end <= end_date)

    runs = query.order_by(PayrollRun.period_start.desc()).all()

    rows = [
        {
            column: getattr(run, column)
            for column in PAYROLL_RUN_EXPORT_COLUMNS
        }
        for run in runs
    ]

    content, media_type = generate_export(
        rows,
        PAYROLL_RUN_EXPORT_COLUMNS,
        file_format,
        "Payroll Runs",
    )

    extension = "xlsx" if file_format == "xlsx" else "csv"

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="payroll_runs.{extension}"'
            )
        },
    )


@router.get("/runs/{run_id}/items/export")
def export_payroll_items(
    run_id: str,
    format: str = Query(default="csv"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    file_format = format.lower()

    if file_format not in {"csv", "xlsx"}:
        raise HTTPException(
            status_code=400,
            detail="Unsupported export format. Use csv or xlsx.",
        )

    run = db.get(PayrollRun, run_id)

    if not run:
        raise HTTPException(
            status_code=404,
            detail="Payroll run not found.",
        )

    results = (
        db.query(PayrollItem, Employee)
        .join(Employee, PayrollItem.employee_id == Employee.employee_id)
        .filter(PayrollItem.run_id == run_id)
        .order_by(Employee.full_name)
        .all()
    )

    rows = []

    for item, employee in results:
        row = {
            column: getattr(item, column)
            for column in PAYROLL_ITEM_EXPORT_COLUMNS
            if hasattr(item, column)
        }
        row["employee_name"] = employee.full_name
        row["work_email"] = employee.work_email
        rows.append(row)

    content, media_type = generate_export(
        rows,
        PAYROLL_ITEM_EXPORT_COLUMNS,
        file_format,
        "Payroll Items",
    )

    extension = "xlsx" if file_format == "xlsx" else "csv"

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="payroll_{run_id}.{extension}"'
            )
        },
    )



# --------------------------------------------------
# INDIVIDUAL EMPLOYEE PAYSLIP
# --------------------------------------------------

@router.get("/runs/{run_id}/employees/{employee_id}/payslip")
def download_payslip(
    run_id: str,
    employee_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    run = db.get(PayrollRun, run_id)

    if not run:
        raise HTTPException(
            status_code=404,
            detail="Payroll run not found.",
        )

    if run.status not in {"APPROVED", "PAID"}:
        raise HTTPException(
            status_code=409,
            detail="Payslips are available only for approved or paid payroll runs.",
        )

    result = (
        db.query(PayrollItem, Employee)
        .join(Employee, PayrollItem.employee_id == Employee.employee_id)
        .filter(
            PayrollItem.run_id == run_id,
            PayrollItem.employee_id == employee_id,
        )
        .first()
    )

    if not result:
        raise HTTPException(
            status_code=404,
            detail="Payroll record not found for this employee.",
        )

    item, employee = result

    # Historical department and designation
    department = db.get(Department, item.department_id)
    role = db.get(Role, item.role_id)

    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=10 * mm,
        bottomMargin=14 * mm,
    )

    styles = getSampleStyleSheet()

    styles.add(
        ParagraphStyle(
            name="CompanyTitle",
            parent=styles["Title"],
            fontSize=16,
            leading=18,
            textColor=colors.HexColor("#17365D"),
            alignment=TA_CENTER,
            spaceAfter=2,
        )
    )

    styles.add(
        ParagraphStyle(
            name="PayslipSubtitle",
            parent=styles["Heading2"],
            fontSize=11,
            leading=13,
            alignment=TA_CENTER,
            spaceAfter=5,
        )
    )

    styles.add(
        ParagraphStyle(
            name="CompactHeading",
            parent=styles["Heading3"],
            fontSize=9,
            leading=11,
            spaceBefore=3,
            spaceAfter=3,
        )
    )

    styles.add(
        ParagraphStyle(
            name="CompactBody",
            parent=styles["Normal"],
            fontSize=8,
            leading=10,
        )
    )

    elements = [
        Paragraph("LEDGERFORGE", styles["CompanyTitle"]),
        Paragraph("EMPLOYEE PAYSLIP", styles["PayslipSubtitle"]),
    ]

    # Employee information
    employee_data = [
        ["Employee ID", employee.employee_id],
        ["Employee Name", employee.full_name],
        ["Email", employee.work_email or "-"],
        [
            "Department",
            department.department_name if department else "-",
        ],
        [
            "Designation",
            role.role_title if role else "-",
        ],
        [
            "Pay Period",
            f"{run.period_start:%d-%m-%Y} to {run.period_end:%d-%m-%Y}",
        ],
        [
            "Payment Date",
            run.pay_date.strftime("%d-%m-%Y") if run.pay_date else "-",
        ],
    ]

    employee_table = Table(
        employee_data,
        colWidths=[42 * mm, 128 * mm],
    )

    employee_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAF0F8")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
            ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("PADDING", (0, 0), (-1, -1), 3),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ])
    )

    elements.extend([
        employee_table,
        Spacer(1, 3 * mm),
    ])

    # Earnings
    earnings = [
        ["EARNINGS", "AMOUNT (INR)"],
        ["Basic", item.basic],
        ["HRA", item.hra],
        ["Conveyance", item.conveyance],
        ["Medical", item.medical],
        ["Special Allowance", item.special_allowance],
        ["Overtime Pay", item.overtime_pay],
        ["Variable Pay", item.variable_pay],
        ["Gross Pay", item.gross_pay],
    ]

    # Deductions
    deductions = [
        ["DEDUCTIONS", "AMOUNT (INR)"],
        ["Employee PF", item.pf_employee],
        ["Employee ESI", item.esi_employee],
        ["Professional Tax", item.professional_tax],
        ["TDS", item.tds],
        ["Other Deductions", item.other_deductions],
        ["Total Deductions", item.total_deductions],
        ["NET PAY", item.net_pay],
    ]

    def money_rows(rows):
        return [
            [
                label,
                f"{float(amount or 0):,.2f}" if index else amount,
            ]
            for index, (label, amount) in enumerate(rows)
        ]

    table_style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17365D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("PADDING", (0, 0), (-1, -1), 3),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ])

    earnings_table = Table(
        money_rows(earnings),
        colWidths=[115 * mm, 55 * mm],
    )
    earnings_table.setStyle(table_style)

    deductions_table = Table(
        money_rows(deductions),
        colWidths=[115 * mm, 55 * mm],
    )
    deductions_table.setStyle(table_style)

    elements.extend([
        Paragraph("Earnings", styles["CompactHeading"]),
        earnings_table,
        Spacer(1, 2 * mm),
        Paragraph("Deductions", styles["CompactHeading"]),
        deductions_table,
        Spacer(1, 3 * mm),
    ])

    # Employer contributions
    employer_data = [
        ["EMPLOYER CONTRIBUTIONS", "AMOUNT (INR)"],
        [
            "Employer PF",
            f"{float(item.pf_employer or 0):,.2f}",
        ],
        [
            "Employer ESI",
            f"{float(item.esi_employer or 0):,.2f}",
        ],
    ]

    employer_table = Table(
        employer_data,
        colWidths=[115 * mm, 55 * mm],
    )
    employer_table.setStyle(table_style)

    elements.extend([
        employer_table,
        Spacer(1, 3 * mm),
        Paragraph(
            (
                f"Attendance: Calendar Days: {item.calendar_days or 0} | "
                f"Days Employed: {item.days_employed or 0} | "
                f"LOP: {item.lop_days or 0} | "
                f"Payable Days: {item.payable_days or 0}"
            ),
            styles["CompactBody"],
        ),
    ])

    # Footer disclaimer
    def draw_footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica-Oblique", 7)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawCentredString(
            A4[0] / 2,
            6 * mm,
            "This is a computer-generated payslip.",
        )
        canvas.restoreState()

    doc.build(
        elements,
        onFirstPage=draw_footer,
        onLaterPages=draw_footer,
    )

    pdf_content = buffer.getvalue()
    buffer.close()

    return Response(
        content=pdf_content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="payslip_{employee_id}_{run_id}.pdf"'
            )
        },
    )


# --------------------------------------------------
# BULK PAYSLIP DOWNLOAD - ZIP
# --------------------------------------------------

@router.get("/runs/{run_id}/payslips")
def download_all_payslips(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    run = db.get(PayrollRun, run_id)

    if not run:
        raise HTTPException(
            status_code=404,
            detail="Payroll run not found.",
        )

    if run.status not in {"APPROVED", "PAID"}:
        raise HTTPException(
            status_code=409,
            detail="Payslips are available only for approved or paid payroll runs.",
        )

    employee_ids = (
        db.query(PayrollItem.employee_id)
        .filter(PayrollItem.run_id == run_id)
        .order_by(PayrollItem.employee_id)
        .all()
    )

    if not employee_ids:
        raise HTTPException(
            status_code=404,
            detail="No payroll records found for this run.",
        )

    zip_buffer = BytesIO()

    with ZipFile(zip_buffer, "w", ZIP_DEFLATED) as zip_file:
        for (employee_id,) in employee_ids:
            pdf_response = download_payslip(
                run_id=run_id,
                employee_id=employee_id,
                db=db,
                current_user=current_user,
            )

            zip_file.writestr(
                f"payslip_{employee_id}_{run_id}.pdf",
                pdf_response.body,
            )

    zip_buffer.seek(0)

    return Response(
        content=zip_buffer.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": (
                f'attachment; filename="payslips_{run_id}.zip"'
            )
        },
    )
