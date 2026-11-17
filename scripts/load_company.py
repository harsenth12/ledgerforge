
import pandas as pd
from pathlib import Path
from datetime import date, datetime

from sqlalchemy import delete

from app.config import settings
from app.database import Base, engine, SessionLocal
from app.models import (
    Department,
    Role,
    Employee,
    EmployeeAssignment,
)


MODELS = {
    "departments": (Department, ["department_id"]),
    "roles": (Role, ["role_id"]),
    "employees": (Employee, ["employee_id"]),
    "employee_assignments": (
        EmployeeAssignment,
        ["assignment_id"],
    ),
}

DATE_COLUMNS = {
    "employees": [
        "date_of_birth",
        "hire_date",
        "exit_date",
        "resignation_date",
    ],
    "employee_assignments": [
        "effective_from",
        "effective_to",
    ],
}


def read_csv(table):
    """Read and convert a CSV file into database-ready records."""
    path = Path(settings.data_dir) / f"{table}.csv"

    df = pd.read_csv(
        path,
        dtype=str,
        keep_default_na=False,
    )
    df = df.astype(object).where(df != "", None)
    df = df.where(pd.notna(df), None)

    # Convert date columns.
    for column in DATE_COLUMNS.get(table, []):
        df[column] = df[column].map(
            lambda value: (
                date.fromisoformat(str(value))
                if value is not None
                and str(value).strip()
                and str(value).strip().lower() != "nan"
                else None
            )
        )

    # Convert employee creation timestamps.
    if table == "employees":
        df["created_at"] = df["created_at"].map(
            lambda value: datetime.fromisoformat(value)
            if value
            else None
        )

    # Convert numeric columns.
    integer_columns = {
        "roles": [
            "level",
            "band_min_annual",
            "band_mid_annual",
            "band_max_annual",
            "band_year",
        ],
        "employees": [
            "prior_experience_years",
            "career_gap_months",
            "commute_distance_km",
            "notice_period_days",
        ],
        "employee_assignments": ["job_level"],
    }

    for column in integer_columns.get(table, []):
        df[column] = df[column].map(
            lambda value: (
                int(value)
                if value
                and column not in (
                    "prior_experience_years",
                    "commute_distance_km",
                )
                else (
                    float(value)
                    if value
                    else None
                )
            )
        )

    # These employee fields may contain decimal values.
    if table == "employees":
        for column in (
            "prior_experience_years",
            "commute_distance_km",
        ):
            df[column] = df[column].map(
                lambda value: (
                    float(value)
                    if value is not None
                    else None
                )
            )

    return df.to_dict("records")


def main():
    """Load company CSV data into the database."""
    Base.metadata.create_all(engine)

    data = {
        table: read_csv(table)
        for table in MODELS
    }

    with SessionLocal() as db:
        with db.begin():
            # Delete children before parents to respect foreign keys.
            for table in (
                "employee_assignments",
                "employees",
                "roles",
                "departments",
            ):
                db.execute(delete(MODELS[table][0]))

            # Parent tables first.
            db.add_all(
                Department(**row)
                for row in data["departments"]
            )
            db.flush()

            db.add_all(
                Role(**row)
                for row in data["roles"]
            )
            db.flush()

            # Insert employees without managers first to avoid
            # self-referencing foreign-key ordering problems.
            manager_ids = {}
            for row in data["employees"]:
                manager_id = row["manager_id"]
                if (
                    pd.isna(manager_id)
                    or str(manager_id).strip().lower() in {"", "nan"}
                ):
                    manager_id = None
                manager_ids[row["employee_id"]] = manager_id

            employees = [
                Employee(**{**row, "manager_id": None})
                for row in data["employees"]
            ]

            db.add_all(employees)
            db.flush()

            # Restore manager relationships after employees exist.
            for employee_id, manager_id in manager_ids.items():
                if manager_id:
                    db.query(Employee).filter_by(
                        employee_id=employee_id
                    ).update(
                        {"manager_id": manager_id},
                        synchronize_session=False,
                    )

            db.flush()

            # Load employee assignments after employees and roles.
            db.add_all(
                EmployeeAssignment(**row)
                for row in data["employee_assignments"]
            )
            db.flush()

            # Verify loaded row counts before committing.
            for table, (model, _) in MODELS.items():
                actual = db.query(model).count()
                expected = len(data[table])

                if actual != expected:
                    raise RuntimeError(
                        f"{table}: expected {expected} rows, "
                        f"found {actual}"
                    )

    print("Load completed successfully:")

    for table, (_, _) in MODELS.items():
        print(f"{table}: {len(data[table])} rows")


if __name__ == "__main__":
    main()
