
import argparse
import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import SalaryComponent, SalaryRevision, SalaryStructure


def read_rows(filename):
    path = Path(settings.data_dir) / filename

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def required_date(value, field):
    if not value:
        raise ValueError(f"{field} cannot be empty")

    return date.fromisoformat(value)


def optional_date(value):
    return date.fromisoformat(value) if value else None


def required_decimal(value, field):
    try:
        result = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"Invalid decimal in {field}: {value!r}")

    if not result.is_finite():
        raise ValueError(f"Non-finite decimal in {field}")

    return result


def optional_decimal(value, field):
    return required_decimal(value, field) if value else None


def load_salary(exclude_invalid=False):
    components = read_rows("salary_components.csv")
    revisions = read_rows("salary_revisions.csv")
    structures = read_rows("salary_structures.csv")

    component_objects = [
        SalaryComponent(
            component_id=r["component_id"],
            component_name=r["component_name"],
            component_type=r["component_type"],
            taxable=r["taxable"],
            calculation_rule=r["calculation_rule"] or None,
            is_fixed=r["is_fixed"],
        )
        for r in components
    ]

    revision_objects = [
        SalaryRevision(
            revision_id=r["revision_id"],
            employee_id=r["employee_id"],
            effective_from=required_date(
                r["effective_from"], "effective_from"
            ),
            revision_reason=r["revision_reason"],
            previous_annual_fixed=optional_decimal(
                r["previous_annual_fixed"], "previous_annual_fixed"
            ),
            new_annual_fixed=required_decimal(
                r["new_annual_fixed"], "new_annual_fixed"
            ),
            pct_change=optional_decimal(
                r["pct_change"], "pct_change"
            ),
            role_id_after=r["role_id_after"] or None,
            approved_by=r["approved_by"] or None,
            created_at=(
                datetime.fromisoformat(r["created_at"])
                if r["created_at"]
                else None
            ),
        )
        for r in revisions
    ]

    structure_objects = [
        SalaryStructure(
            structure_id=r["structure_id"],
            employee_id=r["employee_id"],
            component_id=r["component_id"],
            component_name=r["component_name"],
            component_type=r["component_type"],
            monthly_amount=required_decimal(
                r["monthly_amount"], "monthly_amount"
            ),
            effective_from=required_date(
                r["effective_from"], "effective_from"
            ),
            effective_to=optional_date(r["effective_to"]),
            revision_id=r["revision_id"],
        )
        for r in structures
    ]

    # Identify invalid ranges without modifying the source CSV.
    invalid_ids = {
        row.structure_id
        for row in structure_objects
        if row.effective_to
        and row.effective_to < row.effective_from
    }

    if invalid_ids and not exclude_invalid:
        raise ValueError(
            f"Found {len(invalid_ids)} invalid salary ranges: "
            f"{', '.join(sorted(invalid_ids))}. "
            "Review the audit report. To explicitly exclude these rows, "
            "rerun with --exclude-invalid."
        )

    if invalid_ids:
        structure_objects = [
            row
            for row in structure_objects
            if row.structure_id not in invalid_ids
        ]

        print(
            f"Explicitly excluding {len(invalid_ids)} invalid "
            "salary structures. Source CSV remains unchanged."
        )

    with SessionLocal() as db:
        with db.begin():
            # Never overwrite or partially duplicate existing salary data.
            if any(
                db.scalar(select(model).limit(1)) is not None
                for model in (
                    SalaryComponent,
                    SalaryRevision,
                    SalaryStructure,
                )
            ):
                raise RuntimeError(
                    "Salary tables are not empty. Nothing was loaded; "
                    "inspect existing salary data before retrying."
                )

            db.add_all(component_objects)
            db.flush()

            db.add_all(revision_objects)
            db.flush()

            db.add_all(structure_objects)
            db.flush()

            print(
                f"Successfully loaded {len(component_objects)} components, "
                f"{len(revision_objects)} revisions, "
                f"{len(structure_objects)} structures."
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Load salary data from CSV files."
    )

    parser.add_argument(
        "--exclude-invalid",
        action="store_true",
        help="Explicitly exclude salary structures with invalid date ranges.",
    )

    args = parser.parse_args()

    load_salary(exclude_invalid=args.exclude_invalid)
