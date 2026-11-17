"""Seed the Compose database once, recording completed seed steps."""

from sqlalchemy import text

from app.database import engine
from scripts import (
    load_attendance_leave,
    load_company,
    load_expenses,
    load_invoicing,
    load_salary,
    load_tax_rules,
    seed_accounting,
)


SEEDERS = (
    ("company", load_company.main),
    ("salary", lambda: load_salary.load_salary(exclude_invalid=True)),
    ("accounting", seed_accounting.main),
    ("attendance_leave", load_attendance_leave.main),
    ("expenses", load_expenses.main),
    ("invoicing", load_invoicing.main),
    ("tax_rules", load_tax_rules.main),
)


def _completed_steps() -> set[str]:
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE IF NOT EXISTS ledgerforge_seed_steps "
                "(step VARCHAR(40) PRIMARY KEY, "
                "completed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP)"
            )
        )
        result = connection.execute(
            text("SELECT step FROM ledgerforge_seed_steps")
        )
        return set(result.scalars())


def _mark_step_complete(step: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO ledgerforge_seed_steps (step) "
                "VALUES (:step)"
            ),
            {"step": step},
        )


def main() -> None:
    completed = _completed_steps()

    for step, seed in SEEDERS:
        if step in completed:
            print(f"Skipping completed seed step: {step}")
            continue

        print(f"Running seed step: {step}")
        seed()
        _mark_step_complete(step)

    print("Compose database seed completed.")


if __name__ == "__main__":
    main()
