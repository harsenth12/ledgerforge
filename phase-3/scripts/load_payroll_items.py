import csv
from decimal import Decimal
from pathlib import Path

from app.database import SessionLocal
from app.models import PayrollItem

source = Path("03_Data/csv/payroll_items.csv")

FIELDS = [
    "payroll_item_id", "run_id", "employee_id",
    "basic", "hra", "conveyance", "medical",
    "special_allowance", "overtime_pay", "variable_pay",
    "gross_pay", "pf_employee", "esi_employee",
    "professional_tax", "tds", "other_deductions",
    "total_deductions", "net_pay",
]

MONEY_FIELDS = FIELDS[3:]

with SessionLocal() as db:
    added = 0
    updated = 0

    with source.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            values = {field: row[field] for field in FIELDS}

            for field in MONEY_FIELDS:
                values[field] = Decimal(values[field] or "0")

            if db.get(PayrollItem, values["payroll_item_id"]):
                updated += 1
            else:
                added += 1

            db.merge(PayrollItem(**values))

    db.commit()

    print(f"New payroll items: {added}")
    print(f"Existing official items refreshed: {updated}")
    print(f"Total payroll items: {db.query(PayrollItem).count()}")