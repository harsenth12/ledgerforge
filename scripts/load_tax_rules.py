import csv
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.config import settings
from app.database import SessionLocal
from app.models import TaxSlab, TaxParameter, StatutoryRate


def read_csv(filename):
    path = Path(settings.data_dir) / filename
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def main():
    slabs = read_csv("tax_slabs.csv")
    parameters = read_csv("tax_parameters.csv")
    rates = read_csv("statutory_rates.csv")

    financial_year_dates = {}
    for row in slabs:
        fy = row["financial_year"]
        effective = date.fromisoformat(row["effective_from"])
        financial_year_dates[fy] = min(
            financial_year_dates.get(fy, effective), effective
        )

    with SessionLocal() as db:
        added_slabs = 0
        added_parameters = 0
        added_rates = 0

        for row in slabs:
            if db.get(TaxSlab, row["slab_id"]):
                continue

            db.add(TaxSlab(
                slab_id=row["slab_id"],
                regime=row["regime"],
                financial_year=row["financial_year"],
                income_from=Decimal(row["income_from"]),
                income_to=Decimal(row["income_to"]) if row["income_to"] else None,
                rate_percent=Decimal(row["rate_percent"]),
                effective_from=date.fromisoformat(row["effective_from"]),
                effective_to=None,
                note=row["note"],
            ))
            added_slabs += 1

        for fy, effective_from in financial_year_dates.items():
            fy_code = fy.replace("FY", "").replace("-", "")
            for row in parameters:
                parameter_id = (
                    f"TP-{fy_code}-{row['parameter']}"
                    .upper().replace("_", "-")[:30]
                )

                exists = db.query(TaxParameter).filter_by(
                    parameter=row["parameter"],
                    financial_year=fy,
                    regime="ALL",
                    effective_from=effective_from,
                ).first()

                if exists:
                    continue

                db.add(TaxParameter(
                    parameter_id=parameter_id,
                    parameter=row["parameter"],
                    value=Decimal(row["value"]),
                    financial_year=fy,
                    regime="ALL",
                    effective_from=effective_from,
                    effective_to=None,
                    note=row.get("note"),
                ))
                added_parameters += 1

        for row in rates:
            effective_from = date.fromisoformat(row["effective_from"])
            exists = db.query(StatutoryRate).filter_by(
                parameter=row["parameter"],
                effective_from=effective_from,
            ).first()

            if exists:
                continue

            safe_name = re.sub(r"[^A-Z0-9]", "", row["parameter"].upper())[:12]
            rate_id = f"SR-{safe_name}-{effective_from:%Y%m%d}"

            db.add(StatutoryRate(
                rate_id=rate_id,
                parameter=row["parameter"],
                value=Decimal(row["value"]),
                unit=row["unit"],
                effective_from=effective_from,
                effective_to=None,
                note=row["note"],
            ))
            added_rates += 1

        db.commit()

        print(f"Tax slabs added: {added_slabs}")
        print(f"Tax parameters added: {added_parameters}")
        print(f"Statutory rates added: {added_rates}")
        print(f"Total tax slabs: {db.query(TaxSlab).count()}")
        print(f"Total tax parameters: {db.query(TaxParameter).count()}")
        print(f"Total statutory rates: {db.query(StatutoryRate).count()}")


if __name__ == "__main__":
    main()
