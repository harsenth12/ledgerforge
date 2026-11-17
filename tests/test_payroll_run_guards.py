
from datetime import date
from decimal import Decimal

import pytest

from app.services import payroll_run_service as service


class FakeQuery:
    def __init__(self, first_result=None, all_result=None):
        self.first_result = first_result
        self.all_result = all_result

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self.first_result

    def all(self):
        return self.all_result or []


class FakeDB:
    def __init__(self, run=None, query=None):
        self.run = run
        self.query_result = query or FakeQuery()
        self.added = []

    def get(self, model, run_id):
        return self.run

    def query(self, model):
        return self.query_result

    def add(self, obj):
        self.added.append(obj)

    def flush(self):
        pass


def make_run(
    status="PROCESSED",
    journal_entry_id=1,
    total_net=Decimal("1000.00"),
):
    return type(
        "FakePayrollRun",
        (),
        {
            "status": status,
            "journal_entry_id": journal_entry_id,
            "payment_journal_entry_id": None,
            "total_net": total_net,
            "idempotency_key": None,
        },
    )()


# CREATE PAYROLL RUN GUARDS

def test_create_duplicate_payroll_run():
    db = FakeDB(run=object())

    with pytest.raises(ValueError, match="already exists"):
        service.create_payroll_run(
            db,
            "TEST-DUPLICATE",
            date(2026, 10, 1),
            date(2026, 10, 31),
        )

    assert db.added == []


# APPROVAL GUARDS

def test_approve_missing_payroll_run():
    db = FakeDB(run=None)

    with pytest.raises(ValueError, match="not found"):
        service.approve_payroll_run(
            db, "MISSING-RUN", "tester", "key-1"
        )


def test_approve_rejects_non_processed_run():
    db = FakeDB(run=make_run(status="DRAFT"))

    with pytest.raises(ValueError, match="Only PROCESSED"):
        service.approve_payroll_run(
            db, "DRAFT-RUN", "tester", "key-2"
        )


def test_approve_requires_idempotency_key():
    db = FakeDB(run=make_run())

    with pytest.raises(ValueError, match="Idempotency key is required"):
        service.approve_payroll_run(
            db, "RUN-1", "tester", ""
        )


def test_approve_rejects_duplicate_idempotency_key():
    db = FakeDB(
        run=make_run(),
        query=FakeQuery(first_result=object()),
    )

    with pytest.raises(ValueError, match="already been used"):
        service.approve_payroll_run(
            db, "RUN-2", "tester", "duplicate-key"
        )


def test_approve_rejects_run_without_items():
    db = FakeDB(
        run=make_run(),
        query=FakeQuery(first_result=None, all_result=[]),
    )

    with pytest.raises(ValueError, match="without payroll items"):
        service.approve_payroll_run(
            db, "RUN-3", "tester", "unique-key"
        )


# PAYMENT GUARDS

def test_pay_missing_payroll_run():
    db = FakeDB(run=None)

    with pytest.raises(ValueError, match="not found"):
        service.pay_payroll_run(
            db, "MISSING-RUN", date(2026, 10, 31), "tester"
        )


def test_pay_rejects_unapproved_run():
    db = FakeDB(run=make_run(status="PROCESSED"))

    with pytest.raises(ValueError, match="Only APPROVED"):
        service.pay_payroll_run(
            db, "RUN-4", date(2026, 10, 31), "tester"
        )


def test_pay_rejects_missing_accrual_journal():
    db = FakeDB(
        run=make_run(status="APPROVED", journal_entry_id=None)
    )

    with pytest.raises(ValueError, match="accrual journal entry"):
        service.pay_payroll_run(
            db, "RUN-5", date(2026, 10, 31), "tester"
        )


def test_pay_rejects_zero_net_amount():
    db = FakeDB(
        run=make_run(
            status="APPROVED",
            journal_entry_id=10,
            total_net=Decimal("0"),
        )
    )

    with pytest.raises(ValueError, match="greater than zero"):
        service.pay_payroll_run(
            db, "RUN-6", date(2026, 10, 31), "tester"
        )


# REVERSAL GUARDS

def test_reverse_missing_payroll_run():
    db = FakeDB(run=None)

    with pytest.raises(ValueError, match="not found"):
        service.reverse_payroll_run(
            db, "MISSING-RUN", date(2026, 10, 31), "tester"
        )


def test_reverse_rejects_invalid_status():
    db = FakeDB(run=make_run(status="DRAFT"))

    with pytest.raises(ValueError, match="Only APPROVED or PAID"):
        service.reverse_payroll_run(
            db, "RUN-7", date(2026, 10, 31), "tester"
        )


def test_reverse_rejects_missing_accrual_journal():
    db = FakeDB(
        run=make_run(status="APPROVED", journal_entry_id=None)
    )

    with pytest.raises(ValueError, match="accrual journal entry"):
        service.reverse_payroll_run(
            db, "RUN-8", date(2026, 10, 31), "tester"
        )


# STATUTORY RATES CSV

def test_load_statutory_rates(tmp_path, monkeypatch):
    csv_content = (
        "parameter,value\n"
        "PF_EMPLOYEE_RATE,12\n"
        "PF_EMPLOYER_RATE,12\n"
        "ESI_EMPLOYEE_RATE,0.75\n"
    )

    (tmp_path / "statutory_rates.csv").write_text(
        csv_content,
        encoding="utf-8-sig",
    )

    monkeypatch.setattr(service.settings, "data_dir", str(tmp_path))

    rates = service.load_statutory_rates()

    assert rates["PF_EMPLOYEE_RATE"] == Decimal("12")
    assert rates["PF_EMPLOYER_RATE"] == Decimal("12")
    assert rates["ESI_EMPLOYEE_RATE"] == Decimal("0.75")
