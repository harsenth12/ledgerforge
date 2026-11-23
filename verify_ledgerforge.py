
#!/usr/bin/env python3
"""LedgerForge self-check tool.

Usage:
  python verify_ledgerforge.py checks
  python verify_ledgerforge.py checks --data my_export/
  python verify_ledgerforge.py payroll my_payroll.csv
  python verify_ledgerforge.py trial-balance my_tb.csv
  python verify_ledgerforge.py summary
"""

import sys
import os
import argparse
import pandas as pd


HERE = os.path.dirname(os.path.abspath(__file__))
OFFICIAL = os.path.join(HERE, "03_Data", "csv")


def rd(directory, filename, **kwargs):
    return pd.read_csv(
        os.path.join(directory, filename + ".csv"),
        **kwargs
    )


def ok(flag, name, detail):
    print(
        ("PASS  " if flag else "FAIL  ")
        + name + "  -  " + detail
    )
    return flag


def checks(directory):
    je = rd(directory, "journal_entries")
    jl = rd(directory, "journal_lines")
    coa = rd(directory, "chart_of_accounts")

    pr = rd(directory, "payroll_runs")
    pi = rd(directory, "payroll_items")
    inv = rd(directory, "invoices")
    emp = rd(directory, "employees")

    # Normalize account codes for numeric comparisons.
    jl["account_code"] = pd.to_numeric(
        jl["account_code"], errors="coerce"
    )

    r = []

    # 1. Every journal entry balances.
    diff = round(
        jl.debit.sum() - jl.credit.sum(),
        2
    )

    per = jl.groupby("entry_id")[["debit", "credit"]].sum()

    bad = int(
        (
            per.debit.round(2)
            != per.credit.round(2)
        ).sum()
    )

    r.append(
        ok(
            diff == 0 and bad == 0,
            "Every journal entry balances",
            f"debits-credits={diff}, unbalanced entries={bad}"
        )
    )

    # 2. Payroll equals ledger for every posted accrual run.
    pj = jl.merge(
        je[["entry_id", "source_type", "source_id"]],
        on="entry_id"
    )

    pj = pj[
        (pj.source_type == "PAYROLL_RUN")
        & pj.account_code.between(5001, 5005)
    ]

    led = (
        pj.groupby("source_id").debit.sum().round(2)
    )

    # A journal_entry_id is assigned after the accrual
    # journal entry has been posted successfully.
    posted_pr = pr[
        pr["journal_entry_id"].notna()
    ].copy()

    run = (
        posted_pr.set_index("run_id")[
            "total_employer_cost"
        ]
        .astype(float)
        .round(2)
    )

    # Compare both sides:
    # 1. Posted payroll runs missing ledger entries.
    # 2. Payroll ledger entries without a posted run.
    all_ids = run.index.union(led.index)

    differences = (
        run.reindex(all_ids, fill_value=0)
        - led.reindex(all_ids, fill_value=0)
    ).abs()

    mx = (
        float(differences.max())
        if len(differences)
        else 0.0
    )

    mismatches = int(
        (differences >= 0.01).sum()
    )

    unposted = int(
        pr["journal_entry_id"].isna().sum()
    )

    r.append(
        ok(
            mx < 0.01,
            "Payroll equals ledger, every posted run",
            (
                f"largest difference={mx:.2f}, "
                f"mismatched runs={mismatches}, "
                f"unposted runs excluded={unposted}"
            )
        )
    )

    # 3. Receivables equal open invoices.
    ar = jl[
        jl.account_code == 1100
    ]

    arb = round(
        ar.debit.sum() - ar.credit.sum(),
        2
    )

    op = round(
        inv[
            inv.status.isin(
                ["SENT", "OVERDUE", "PARTIALLY_PAID"]
            )
        ].balance_due.sum(),
        2
    )

    r.append(
        ok(
            abs(arb - op) < 0.01,
            "Receivables equal open invoices",
            (
                f"ledger 1100={arb:,.2f}, "
                f"open (sent/overdue/part-paid) "
                f"invoices={op:,.2f}"
            )
        )
    )

    # 4. Payroll employees exist.
    miss = int(
        (~pi.employee_id.isin(emp.employee_id)).sum()
    )

    r.append(
        ok(
            miss == 0,
            "Payroll employees exist",
            f"payroll rows with unknown employee={miss}"
        )
    )

    # 5. Nobody is paid after leaving.
    x = pi.merge(
        emp[["employee_id", "exit_date"]],
        on="employee_id"
    )

    x = x[
        x.exit_date.notna()
    ]

    late = int(
        (
            pd.to_datetime(x.period_start)
            > pd.to_datetime(x.exit_date)
        ).sum()
    )

    r.append(
        ok(
            late == 0,
            "Nobody is paid after leaving",
            f"payroll rows after exit_date={late}"
        )
    )

    print(
        f"\n{sum(r)}/{len(r)} checks passed"
    )

    return all(r)


def payroll(csv, directory):
    mine = pd.read_csv(csv)

    off = rd(directory, "payroll_items")[
        [
            "run_id",
            "employee_id",
            "gross_pay",
            "total_deductions",
            "net_pay"
        ]
    ]

    m = off.merge(
        mine,
        on=["run_id", "employee_id"],
        how="left",
        suffixes=("", "_mine")
    )

    found = m.net_pay_mine.notna().sum()

    print(
        f"Rows expected {len(off)}, "
        f"rows found in your file {found}"
    )

    bad = pd.Series(
        False,
        index=m.index
    )

    for column in [
        "gross_pay",
        "total_deductions",
        "net_pay"
    ]:
        if column + "_mine" in m:
            bad |= (
                m[column] - m[column + "_mine"]
            ).abs() > 0.01

    bad |= m.net_pay_mine.isna()

    good = int(
        (~bad).sum()
    )

    percentage = (
        100 * good / len(off)
        if len(off)
        else 100.0
    )

    print(
        f"Exact matches (within 1 paisa): "
        f"{good}/{len(off)} = {percentage:.2f}%"
    )

    if bad.any():
        print(
            "\nFirst mismatches "
            "(compare these rows by hand):"
        )
        print(
            m[bad].head(8).to_string(index=False)
        )

    return not bad.any()


def tb(csv, directory):
    jl = rd(directory, "journal_lines")

    # Normalize account codes in both datasets.
    jl["account_code"] = pd.to_numeric(
        jl["account_code"],
        errors="coerce"
    )

    mine = pd.read_csv(csv)

    mine["account_code"] = pd.to_numeric(
        mine["account_code"],
        errors="coerce"
    )

    off = (
        jl.groupby("account_code")[
            ["debit", "credit"]
        ]
        .sum()
        .round(2)
    )

    mine = (
        mine.groupby("account_code")[
            ["debit", "credit"]
        ]
        .sum()
        .round(2)
    )

    j = off.join(
        mine,
        rsuffix="_mine",
        how="outer"
    ).fillna(0)

    j["bad"] = (
        (j.debit - j.debit_mine).abs() > 0.01
    ) | (
        (j.credit - j.credit_mine).abs() > 0.01
    )

    print(
        f"Accounts compared: {len(j)}, "
        f"mismatched: {int(j.bad.sum())}"
    )

    if j.bad.any():
        print(
            j[j.bad].head(10)
        )

    return not j.bad.any()


def summary(directory):
    jl = rd(directory, "journal_lines")
    coa = rd(directory, "chart_of_accounts")
    pr = rd(directory, "payroll_runs")

    jl["account_code"] = pd.to_numeric(
        jl["account_code"],
        errors="coerce"
    )

    coa["account_code"] = pd.to_numeric(
        coa["account_code"],
        errors="coerce"
    )

    m = jl.merge(
        coa[["account_code", "account_type"]],
        on="account_code"
    )

    m["net"] = m.credit - m.debit

    g = m.groupby("account_type").net.sum()

    revenue = g.get("INCOME", 0)
    expenses = -g.get("EXPENSE", 0)
    profit = revenue + g.get("EXPENSE", 0)

    print(
        f"Revenue  {revenue:,.2f}\n"
        f"Expenses {expenses:,.2f}\n"
        f"Profit   {profit:,.2f}\n"
        f"Payroll runs {len(pr)}, "
        f"employer cost "
        f"{pr.total_employer_cost.sum():,.2f}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "cmd",
        choices=[
            "checks",
            "payroll",
            "trial-balance",
            "summary"
        ]
    )

    parser.add_argument(
        "file",
        nargs="?"
    )

    parser.add_argument(
        "--data",
        default=OFFICIAL
    )

    args = parser.parse_args()

    if args.cmd in (
        "payroll",
        "trial-balance"
    ) and not args.file:
        parser.error(
            f"{args.cmd} requires a CSV file argument"
        )

    result = {
        "checks": lambda: checks(args.data),
        "summary": lambda: summary(args.data),
        "payroll": lambda: payroll(
            args.file,
            args.data
        ),
        "trial-balance": lambda: tb(
            args.file,
            args.data
        )
    }[args.cmd]()

    sys.exit(
        0 if result in (True, None) else 1
    )
