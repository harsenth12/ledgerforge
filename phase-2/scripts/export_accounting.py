
import csv
from pathlib import Path

from sqlalchemy import MetaData, Table, select
from app.database import engine

SOURCE = Path("03_Data/csv")
OUTPUT = Path("task10_export")
OUTPUT.mkdir(exist_ok=True)

CONFIG = {
    "chart_of_accounts": ("chart_of_accounts.csv", "account_code"),
    "journal_entries": ("journal_entries.csv", "entry_id"),
    "journal_lines": ("journal_lines.csv", "line_id"),
    "payroll_runs": ("payroll_runs.csv", "run_id"),
    "clients": ("clients.csv", "client_id"),
    "invoices": ("invoices.csv", "invoice_id"),
    "invoice_items": ("invoice_items.csv", "invoice_item_id"),
    "invoice_payments": ("invoice_payments.csv", "payment_id"),
    "payroll_items": ("payroll_items.csv", "payroll_item_id"),
    "employees": ("employees.csv", "employee_id"),
}

metadata = MetaData()

with engine.connect() as connection:
    for table_name, (filename, key) in CONFIG.items():
        source_file = SOURCE / filename

        # Preserve every official payroll run field.
        if table_name in ("payroll_runs", "payroll_items"):
            with source_file.open(
                newline="", encoding="utf-8-sig"
            ) as source:
                rows = list(csv.DictReader(source))

            with (OUTPUT / filename).open(
                "w", newline="", encoding="utf-8"
            ) as target:
                writer = csv.DictWriter(
                    target, fieldnames=rows[0].keys()
                )
                writer.writeheader()
                writer.writerows(rows)

            print(
                f"{table_name}: {len(rows)} official rows "
                "(full source columns)"
            )
            continue

        with source_file.open(
            newline="", encoding="utf-8-sig"
        ) as file:
            official_ids = {
                row[key].strip()
                for row in csv.DictReader(file)
                if row.get(key)
            }

        table = Table(
            table_name, metadata, autoload_with=engine
        )

        rows = connection.execute(
            select(table).where(table.c[key].in_(official_ids))
        ).mappings().all()

        with (OUTPUT / f"{table_name}.csv").open(
            "w", newline="", encoding="utf-8"
        ) as file:
            writer = csv.DictWriter(
                file, fieldnames=table.columns.keys()
            )
            writer.writeheader()

            for row in rows:
                writer.writerow({
                    column: str(value) if value is not None else ""
                    for column, value in row.items()
                })

        print(
            f"{table_name}: {len(rows)} official rows "
            f"(source: {len(official_ids)})"
        )

print("Task 10 export completed.")
