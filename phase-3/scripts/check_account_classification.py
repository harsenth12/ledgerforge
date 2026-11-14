
from datetime import date
from decimal import Decimal

from sqlalchemy import func

from app.database import get_db
from app.models import ChartOfAccount, JournalEntry, JournalLine

AS_OF_DATE = date(2030, 12, 31)


def main():
    db = next(get_db())

    try:
        rows = (
            db.query(
                ChartOfAccount.account_type,
                ChartOfAccount.statement,
                ChartOfAccount.normal_balance,
                ChartOfAccount.is_group,
                func.count(
                    ChartOfAccount.account_code
                ).label("account_count"),
                func.coalesce(
                    func.sum(JournalLine.debit), 0
                ).label("debit"),
                func.coalesce(
                    func.sum(JournalLine.credit), 0
                ).label("credit"),
            )
            .join(
                JournalLine,
                JournalLine.account_code
                == ChartOfAccount.account_code,
            )
            .join(
                JournalEntry,
                JournalEntry.entry_id == JournalLine.entry_id,
            )
            .filter(
                JournalEntry.status == "POSTED",
                JournalEntry.entry_date <= AS_OF_DATE,
                ChartOfAccount.is_group == "N",
            )
            .group_by(
                ChartOfAccount.account_type,
                ChartOfAccount.statement,
                ChartOfAccount.normal_balance,
                ChartOfAccount.is_group,
            )
            .all()
        )

        print("\n========== ACCOUNT CLASSIFICATION ==========")

        for row in rows:
            debit = Decimal(str(row.debit or 0))
            credit = Decimal(str(row.credit or 0))

            print(
                f"\nAccount Type: {row.account_type}"
                f"\nStatement: {row.statement}"
                f"\nNormal Balance: {row.normal_balance}"
                f"\nGroup: {row.is_group}"
                f"\nAccount Count: {row.account_count}"
                f"\nDebit: {debit}"
                f"\nCredit: {credit}"
            )

        print("\n========== ACCOUNTS WITH UNEXPECTED TYPES ==========")

        unexpected = (
            db.query(
                ChartOfAccount.account_code,
                ChartOfAccount.account_name,
                ChartOfAccount.account_type,
                ChartOfAccount.statement,
                ChartOfAccount.normal_balance,
            )
            .filter(
                ChartOfAccount.is_group == "N",
                ~ChartOfAccount.account_type.in_([
                    "ASSET",
                    "LIABILITY",
                    "EQUITY",
                    "INCOME",
                    "EXPENSE",
                ]),
            )
            .all()
        )

        for account in unexpected:
            print(
                account.account_code,
                account.account_name,
                account.account_type,
                account.statement,
                account.normal_balance,
            )

        if not unexpected:
            print("No unexpected account types found.")

    finally:
        db.close()


if __name__ == "__main__":
    main()
