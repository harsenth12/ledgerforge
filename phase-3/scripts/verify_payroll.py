import csv
from decimal import Decimal
from pathlib import Path

from app.config import settings


def read_rows(filename):
    path = Path(settings.data_dir) / filename
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def money(value):
    return Decimal(value or "0").quantize(Decimal("0.01"))


def main():
    rows = read_rows("payroll_items.csv")
    gross_errors = []
    deduction_errors = []
    net_errors = []

    for row in rows:
        employee_id = row["employee_id"]
        run_id = row["run_id"]

        expected_gross = money(row["earned_fixed_pay"]) + money(row["overtime_pay"]) + money(row["variable_pay"])
        expected_deductions = (
            money(row["pf_employee"])
            + money(row["esi_employee"])
            + money(row["professional_tax"])
            + money(row["tds"])
            + money(row["other_deductions"])
        )
        expected_net = money(row["gross_pay"]) - money(row["total_deductions"])

        if money(row["gross_pay"]) != expected_gross:
            gross_errors.append((run_id, employee_id, row["gross_pay"], str(expected_gross)))

        if money(row["total_deductions"]) != expected_deductions:
            deduction_errors.append((run_id, employee_id, row["total_deductions"], str(expected_deductions)))

        if money(row["net_pay"]) != expected_net:
            net_errors.append((run_id, employee_id, row["net_pay"], str(expected_net)))

    print(f"Payroll rows checked: {len(rows)}")
    print(f"Gross arithmetic mismatches: {len(gross_errors)}")
    print(f"Deduction arithmetic mismatches: {len(deduction_errors)}")
    print(f"Net pay arithmetic mismatches: {len(net_errors)}")


if __name__ == "__main__":
    main()
