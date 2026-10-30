import csv
from datetime import date, datetime
from pathlib import Path

from app.database import SessionLocal
from app.models import PayrollRun

source = Path("03_Data/csv/payroll_runs.csv")

with SessionLocal() as db:
    added = 0
    for row in csv.DictReader(source.open(encoding="utf-8-sig")):
        if db.get(PayrollRun, row["run_id"]):
            continue

        db.add(PayrollRun(
            run_id=row["run_id"],
            period_start=date.fromisoformat(row["period_start"]),
            period_end=date.fromisoformat(row["period_end"]),
            status=row["status"],
            created_at=datetime.fromisoformat(row["created_at"]),
        ))
        added += 1

    db.commit()
    print(f"Official payroll runs added: {added}")
    print(f"Total payroll runs: {db.query(PayrollRun).count()}")