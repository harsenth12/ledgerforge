
from datetime import date
from decimal import Decimal
from uuid import uuid4

from app.database import SessionLocal
from app.models import PayrollItem, PayrollRun
from app.services.statutory_report_service import (
    generate_pf_report,
    generate_esi_report,
    generate_tds_report,
)


def test_statutory_reports_reconcile_with_payroll_items():
    db = SessionLocal()
    run_id = f"TEST-STAT-{uuid4().hex[:8]}"

    try:
        run = PayrollRun(
            run_id=run_id,
            period_start=date(2099, 10, 1),
            period_end=date(2099, 10, 31),
            status="PROCESSED",
            employees_paid=1,
            total_gross=Decimal("30000.00"),
            total_deductions=Decimal("3425.00"),
            total_net=Decimal("26575.00"),
            total_employer_contributions=Decimal("2775.00"),
            total_employer_cost=Decimal("32775.00"),
        )
        db.add(run)

        db.add(PayrollItem(
            payroll_item_id=f"{run_id}-ITEM",
            run_id=run_id,
            employee_id="EMP-0121",
            basic=Decimal("15000.00"),
            hra=Decimal("7000.00"),
            conveyance=Decimal("2000.00"),
            medical=Decimal("1000.00"),
            special_allowance=Decimal("5000.00"),
            overtime_pay=Decimal("0.00"),
            variable_pay=Decimal("0.00"),
            gross_pay=Decimal("30000.00"),
            pf_employee=Decimal("1800.00"),
            esi_employee=Decimal("225.00"),
            pf_employer=Decimal("1800.00"),
            esi_employer=Decimal("975.00"),
            professional_tax=Decimal("200.00"),
            tds=Decimal("1200.00"),
            other_deductions=Decimal("0.00"),
            total_deductions=Decimal("3425.00"),
            net_pay=Decimal("26575.00"),
        ))

        db.flush()

        # Verify PayrollRun totals against PayrollItem
        item = db.query(PayrollItem).filter_by(
            payroll_item_id=f"{run_id}-ITEM"
        ).one()

        employer_contributions = (
            item.pf_employer + item.esi_employer
        )

        assert run.total_gross == item.gross_pay
        assert run.total_deductions == item.total_deductions
        assert run.total_net == item.net_pay
        assert (
            run.total_employer_contributions
            == employer_contributions
        )
        assert run.total_employer_cost == (
            item.gross_pay + employer_contributions
        )

        start = date(2099, 10, 1)
        end = date(2099, 10, 31)

        pf = generate_pf_report(db, start, end)
        esi = generate_esi_report(db, start, end)
        tds = generate_tds_report(db, start, end)

        assert pf["employee_pf_total"] == Decimal("1800.00")
        assert pf["employer_pf_total"] == Decimal("1800.00")
        assert pf["combined_pf_total"] == Decimal("3600.00")

        assert esi["employee_esi_total"] == Decimal("225.00")
        assert esi["employer_esi_total"] == Decimal("975.00")
        assert esi["combined_esi_total"] == Decimal("1200.00")

        assert tds["tds_total"] == Decimal("1200.00")

        assert pf["record_count"] == 1
        assert esi["record_count"] == 1
        assert tds["record_count"] == 1

    finally:
        db.rollback()
        db.close()


def test_statutory_reports_exclude_draft_and_reversed_runs():
    db = SessionLocal()
    run_ids = [
        f"TEST-STAT-{uuid4().hex[:8]}"
        for _ in range(3)
    ]

    try:
        for run_id, status in zip(
            run_ids,
            ["PROCESSED", "DRAFT", "REVERSED"],
        ):
            db.add(PayrollRun(
                run_id=run_id,
                period_start=date(2099, 10, 1),
                period_end=date(2099, 10, 31),
                status=status,
                employees_paid=1,
                total_gross=Decimal("30000.00"),
                total_deductions=Decimal("3200.00"),
                total_net=Decimal("26800.00"),
                total_employer_contributions=Decimal("1800.00"),
                total_employer_cost=Decimal("31800.00"),
            ))

            db.add(PayrollItem(
                payroll_item_id=f"{run_id}-ITEM",
                run_id=run_id,
                employee_id="EMP-0121",
                basic=Decimal("15000.00"),
                hra=Decimal("7000.00"),
                conveyance=Decimal("2000.00"),
                medical=Decimal("1000.00"),
                special_allowance=Decimal("5000.00"),
                overtime_pay=Decimal("0.00"),
                variable_pay=Decimal("0.00"),
                gross_pay=Decimal("30000.00"),
                pf_employee=Decimal("1800.00"),
                esi_employee=Decimal("0.00"),
                pf_employer=Decimal("1800.00"),
                esi_employer=Decimal("0.00"),
                professional_tax=Decimal("200.00"),
                tds=Decimal("1200.00"),
                other_deductions=Decimal("0.00"),
                total_deductions=Decimal("3200.00"),
                net_pay=Decimal("26800.00"),
            ))

        db.flush()

        report = generate_pf_report(
            db,
            date(2099, 10, 1),
            date(2099, 10, 31),
        )

        assert report["record_count"] == 1
        assert report["employee_pf_total"] == Decimal("1800.00")

    finally:
        db.rollback()
        db.close()


def test_statutory_report_rejects_invalid_date_range():
    db = SessionLocal()

    try:
        import pytest

        with pytest.raises(ValueError):
            generate_pf_report(
                db,
                date(2099, 10, 31),
                date(2099, 10, 1),
            )
    finally:
        db.close()
