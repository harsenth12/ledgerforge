
from datetime import date
from decimal import Decimal

from sqlalchemy import func, case

from app.database import get_db
from app.models import ChartOfAccount, JournalEntry, JournalLine


AS_OF_DATE = date(2030, 12, 31)
FINANCIAL_YEAR_START = date(2020, 1, 1)


def money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def get_balance(debit, credit, normal_balance):
    normal_balance = str(normal_balance).strip().upper()

    if normal_balance == "DEBIT":
        return money(debit - credit)

    if normal_balance == "CREDIT":
        return money(credit - debit)

    raise ValueError(f"Invalid normal balance: {normal_balance}")


def main():
    db = next(get_db())

    try:
        fy_debit = case(
            (
                JournalEntry.entry_date >= FINANCIAL_YEAR_START,
                JournalLine.debit,
            ),
            else_=0,
        )

        fy_credit = case(
            (
                JournalEntry.entry_date >= FINANCIAL_YEAR_START,
                JournalLine.credit,
            ),
            else_=0,
        )

        results = (
            db.query(
                ChartOfAccount.account_code,
                ChartOfAccount.account_name,
                ChartOfAccount.account_type,
                ChartOfAccount.normal_balance,
                ChartOfAccount.is_group,
                ChartOfAccount.statement,
                func.coalesce(
                    func.sum(JournalLine.debit), 0
                ).label("debit"),
                func.coalesce(
                    func.sum(JournalLine.credit), 0
                ).label("credit"),
                func.coalesce(
                    func.sum(fy_debit), 0
                ).label("fy_debit"),
                func.coalesce(
                    func.sum(fy_credit), 0
                ).label("fy_credit"),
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
                func.upper(func.trim(JournalEntry.status)) == "POSTED",
                JournalEntry.entry_date <= AS_OF_DATE,
            )
            .group_by(
                ChartOfAccount.account_code,
                ChartOfAccount.account_name,
                ChartOfAccount.account_type,
                ChartOfAccount.normal_balance,
                ChartOfAccount.is_group,
                ChartOfAccount.statement,
            )
            .order_by(ChartOfAccount.account_code)
            .all()
        )

        totals = {
            "ASSET": Decimal("0.00"),
            "LIABILITY": Decimal("0.00"),
            "EQUITY": Decimal("0.00"),
            "INCOME": Decimal("0.00"),
            "EXPENSE": Decimal("0.00"),
        }

        print("\n========== BALANCE SHEET RECONCILIATION ==========")

        for row in results:
            is_group = str(row.is_group).strip().upper()

            if is_group != "N":
                continue

            account_type = str(row.account_type).strip().upper()

            debit = money(row.debit)
            credit = money(row.credit)

            balance = get_balance(
                debit,
                credit,
                row.normal_balance,
            )

            fy_balance = get_balance(
                money(row.fy_debit),
                money(row.fy_credit),
                row.normal_balance,
            )

            if account_type in ("ASSET", "LIABILITY", "EQUITY"):
                totals[account_type] += balance

            elif account_type in ("INCOME", "EXPENSE"):
                totals[account_type] += fy_balance

            print(
                f"\n{row.account_code} | {row.account_name}"
                f"\n  Type: {account_type}"
                f" | Normal: {row.normal_balance}"
                f" | Group: {row.is_group}"
                f"\n  Debit: {debit}"
                f" | Credit: {credit}"
                f" | Closing balance: {balance}"
                f"\n  Financial-year balance: {fy_balance}"
                f"\n  Statement: {row.statement}"
            )

        current_profit = money(
            totals["INCOME"] - totals["EXPENSE"]
        )

        assets = money(totals["ASSET"])
        liabilities = money(totals["LIABILITY"])
        equity = money(totals["EQUITY"])

        liabilities_and_equity = money(
            liabilities + equity + current_profit
        )

        difference = money(
            assets - liabilities_and_equity
        )

        print("\n========== FINANCIAL TOTALS ==========")

        for name, amount in totals.items():
            print(f"{name}: {money(amount)}")

        print("\n========== BALANCE SHEET ==========")
        print("Assets:", assets)
        print("Liabilities:", liabilities)
        print("Equity:", equity)
        print("Current Profit:", current_profit)
        print("Liabilities + Equity + Profit:", liabilities_and_equity)
        print("Difference:", difference)
        print("Balanced:", difference == Decimal("0.00"))

        print("\n========== JOURNAL CONTROL ==========")

        journal_control = (
            db.query(
                func.coalesce(
                    func.sum(JournalLine.debit), 0
                ),
                func.coalesce(
                    func.sum(JournalLine.credit), 0
                ),
            )
            .join(
                JournalEntry,
                JournalEntry.entry_id == JournalLine.entry_id,
            )
            .filter(
                func.upper(func.trim(JournalEntry.status)) == "POSTED",
                JournalEntry.entry_date <= AS_OF_DATE,
            )
            .first()
        )

        journal_debit = money(journal_control[0])
        journal_credit = money(journal_control[1])

        print("Posted journal debits:", journal_debit)
        print("Posted journal credits:", journal_credit)
        print(
            "Journal difference:",
            money(journal_debit - journal_credit),
        )

        print("\n========== DIAGNOSTIC COMPLETE ==========")

    finally:
        db.close()


if __name__ == "__main__":
    main()
