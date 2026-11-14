
import csv
from datetime import date
from pathlib import Path

from app.config import settings


def read_rows(filename):
    path = Path(settings.data_dir) / filename
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def main():
    components = read_rows("salary_components.csv")
    revisions = read_rows("salary_revisions.csv")
    structures = read_rows("salary_structures.csv")

    invalid_ranges = []

    for row in structures:
        start = date.fromisoformat(row["effective_from"])
        end = date.fromisoformat(row["effective_to"]) if row["effective_to"] else None

        if end and end < start:
            invalid_ranges.append(row)

    print(f"Components: {len(components)}")
    print(f"Revisions: {len(revisions)}")
    print(f"Structures: {len(structures)}")
    print(f"Invalid effective date ranges: {len(invalid_ranges)}")

    for row in invalid_ranges:
        print(
            f"{row['structure_id']} | {row['employee_id']} | "
            f"{row['revision_id']} | {row['effective_from']} -> "
            f"{row['effective_to']}"
        )

    if invalid_ranges:
        report_path = Path("sample_data/invalid_salary_ranges.csv")
        report_path.parent.mkdir(parents=True, exist_ok=True)

        with report_path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=invalid_ranges[0].keys())
            writer.writeheader()
            writer.writerows(invalid_ranges)

        print(f"Audit report saved to: {report_path}")
    else:
        print("No invalid salary date ranges found.")


if __name__ == "__main__":
    main()
