from decimal import Decimal, ROUND_HALF_UP


ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def money(value: Decimal | int | str) -> Decimal:
    """Quantize a monetary amount to two decimal places."""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def percentage(amount: Decimal, rate_percent: Decimal) -> Decimal:
    """Calculate a percentage and round the result to cents."""
    return money(amount * rate_percent / Decimal("100"))


def prorate(monthly_amount: Decimal, payable_days: int, calendar_days: int) -> Decimal:
    """Prorate a monthly amount by payable calendar days."""
    if calendar_days <= 0:
        raise ValueError("calendar_days must be greater than zero")
    if payable_days < 0 or payable_days > calendar_days:
        raise ValueError("payable_days must be between zero and calendar_days")
    return money(monthly_amount * Decimal(payable_days) / Decimal(calendar_days))

def calculate_earned_fixed(
    components: dict[str, Decimal],
    payable_days: int,
    calendar_days: int,
) -> dict[str, Decimal]:
    """Prorate and round each fixed salary component independently."""
    return {
        component: prorate(amount, payable_days, calendar_days)
        for component, amount in components.items()
    }


def sum_money(amounts: list[Decimal]) -> Decimal:
    """Sum monetary values and round the total to cents."""
    return money(sum(amounts, start=ZERO))

def calculate_pf_employee(
    basic: Decimal,
    applicable: bool,
    rate_percent: Decimal,
    wage_ceiling: Decimal,
) -> Decimal:
    """Calculate employee PF using the configured basic-wage ceiling."""
    if not applicable:
        return ZERO
    pf_wage = min(money(basic), money(wage_ceiling))
    return percentage(pf_wage, rate_percent)


def calculate_esi_employee(
    gross_pay: Decimal,
    monthly_fixed_gross: Decimal,
    applicable: bool,
    rate_percent: Decimal,
    wage_limit: Decimal,
) -> Decimal:
    """Calculate employee ESI when eligibility and wage limit both apply."""
    if not applicable or money(monthly_fixed_gross) > money(wage_limit):
        return ZERO
    return percentage(money(gross_pay), rate_percent)


def calculate_professional_tax(
    gross_pay: Decimal,
    threshold: Decimal,
    monthly_amount: Decimal,
) -> Decimal:
    """Apply the configured monthly PT threshold."""
    if money(gross_pay) >= money(threshold):
        return money(monthly_amount)
    return ZERO

def calculate_overtime(
    monthly_fixed_gross: Decimal,
    overtime_hours: Decimal,
    eligible: bool,
    working_hours_per_month: Decimal,
    multiplier: Decimal,
    monthly_cap_hours: Decimal,
) -> Decimal:
    """Calculate eligible overtime with a monthly paid-hours cap."""
    if not eligible or overtime_hours <= ZERO:
        return ZERO
    paid_hours = min(overtime_hours, monthly_cap_hours)
    hourly_rate = monthly_fixed_gross / working_hours_per_month
    return money(hourly_rate * paid_hours * multiplier)


def calculate_income_tax(
    annual_taxable_income: Decimal,
    slabs: list[dict[str, Decimal | None]],
    standard_deduction: Decimal,
    rebate_threshold: Decimal,
    cess_percent: Decimal,
) -> Decimal:
    """Calculate annual tax using progressive slabs and sample marginal relief."""
    taxable_income = max(
        Decimal("0"),
        annual_taxable_income - standard_deduction,
    )

    if taxable_income <= rebate_threshold:
        return ZERO

    tax = ZERO

    for slab in slabs:
        lower = slab["income_from"]
        upper = slab["income_to"]
        rate = slab["rate_percent"]

        if taxable_income <= lower:
            continue

        taxable_in_slab = (
            taxable_income - lower
            if upper is None
            else min(taxable_income, upper) - lower
        )

        if taxable_in_slab > ZERO:
            tax += percentage(taxable_in_slab, rate)

    tax_with_cess = money(tax + percentage(tax, cess_percent))
    excess_over_threshold = money(taxable_income - rebate_threshold)

    # Sample rule: tax including cess cannot exceed income above the rebate threshold.
    return min(tax_with_cess, excess_over_threshold)

def calculate_monthly_components(
    monthly_fixed_gross: Decimal,
) -> dict[str, Decimal]:
    """Build monthly fixed salary components using sample component rules."""
    gross = money(monthly_fixed_gross)
    basic = money(gross * Decimal("0.40"))
    hra = money(basic * Decimal("0.50"))
    conveyance = Decimal("800.00") if gross < Decimal("20000") else Decimal("1600.00")
    medical = Decimal("0.00") if gross < Decimal("20000") else Decimal("1250.00")
    special = money(gross - basic - hra - conveyance - medical)

    return {
        "basic": basic,
        "hra": hra,
        "conveyance": conveyance,
        "medical": medical,
        "special_allowance": special,
    }


def select_active_salary_components(
    rows: list[dict[str, str]],
    employee_id: str,
    as_of: str,
) -> dict[str, Decimal]:
    """Select salary components active for an employee on a given date."""
    active: dict[str, Decimal] = {}

    for row in rows:
        if row["employee_id"] != employee_id:
            continue
        if row["effective_from"] > as_of:
            continue
        if row.get("effective_to") and row["effective_to"] < as_of:
            continue
        if row["component_type"] != "EARNING":
            continue

        component_id = row["component_id"]
        if component_id in active:
            raise ValueError(
                f"Overlapping active salary rows for {employee_id}: {component_id}"
            )

        active[component_id] = money(row["monthly_amount"])

    return active


def calculate_payable_days(
    calendar_days: int,
    lop_days: Decimal,
) -> Decimal:
    """Calculate payable calendar days after loss-of-pay deductions."""
    if calendar_days <= 0:
        raise ValueError("calendar_days must be greater than zero")
    if lop_days < ZERO or lop_days > Decimal(calendar_days):
        raise ValueError("lop_days must be between zero and calendar_days")

    return Decimal(calendar_days) - lop_days


def calculate_lop_days(statuses: list[str]) -> Decimal:
    """Convert attendance statuses into LOP-day equivalents."""
    lop_days = ZERO

    for status in statuses:
        if status in {"PRESENT", "WFH", "PAID_LEAVE"}:
            continue
        if status in {"ABSENT_LOP", "UNPAID_LEAVE"}:
            lop_days += Decimal("1")
        elif status == "HALF_DAY_UNPAID":
            lop_days += Decimal("0.5")
        else:
            raise ValueError(f"Unknown attendance status: {status}")

    return lop_days


def summarize_attendance(
    records: list[dict[str, str]],
) -> dict[str, Decimal]:
    """Summarize LOP days and recorded overtime hours."""
    statuses = [row["status"] for row in records]
    lop_days = calculate_lop_days(statuses)

    overtime_hours = sum(
        (Decimal(row.get("overtime_hours") or "0") for row in records),
        start=ZERO,
    )

    return {
        "lop_days": lop_days,
        "overtime_hours": overtime_hours,
    }


def calculate_employee_month(
    monthly_fixed_gross: Decimal,
    calendar_days: int,
    lop_days: Decimal,
    overtime_hours: Decimal,
    overtime_eligible: bool,
    variable_pay: Decimal,
    pf_applicable: bool,
    esi_applicable: bool,
    pf_rate: Decimal,
    pf_ceiling: Decimal,
    esi_rate: Decimal,
    esi_limit: Decimal,
    pt_threshold: Decimal,
    pt_amount: Decimal,
    ot_working_hours: Decimal,
    ot_multiplier: Decimal,
    ot_cap_hours: Decimal,
) -> dict[str, Decimal]:
    """Calculate monthly fixed earnings, overtime, and basic deductions."""
    payable_days = calculate_payable_days(calendar_days, lop_days)

    fixed_components = calculate_monthly_components(monthly_fixed_gross)
    earned_components = calculate_earned_fixed(
        fixed_components,
        int(payable_days) if payable_days == payable_days.to_integral_value() else payable_days,
        calendar_days,
    )

    earned_fixed_pay = sum_money(list(earned_components.values()))
    overtime_pay = calculate_overtime(
        monthly_fixed_gross,
        overtime_hours,
        overtime_eligible,
        ot_working_hours,
        ot_multiplier,
        ot_cap_hours,
    )
    variable_pay = money(variable_pay)
    gross_pay = sum_money([earned_fixed_pay, overtime_pay, variable_pay])

    pf_employee = calculate_pf_employee(
        earned_components["basic"], pf_applicable, pf_rate, pf_ceiling
    )
    esi_employee = calculate_esi_employee(
        gross_pay, monthly_fixed_gross, esi_applicable, esi_rate, esi_limit
    )
    professional_tax = calculate_professional_tax(
        gross_pay, pt_threshold, pt_amount
    )
    total_deductions = sum_money([pf_employee, esi_employee, professional_tax])
    net_pay = money(gross_pay - total_deductions)

    return {
        **earned_components,
        "payable_days": payable_days,
        "earned_fixed_pay": earned_fixed_pay,
        "overtime_pay": overtime_pay,
        "variable_pay": variable_pay,
        "gross_pay": gross_pay,
        "pf_employee": pf_employee,
        "esi_employee": esi_employee,
        "professional_tax": professional_tax,
        "total_deductions": total_deductions,
        "net_pay": net_pay,
    }


def select_active_assignment(
    rows: list[dict[str, str]],
    employee_id: str,
    as_of: str,
) -> dict[str, str] | None:
    """Select the employee assignment active on the given date."""
    active_rows = [
        row for row in rows
        if row["employee_id"] == employee_id
        and row["effective_from"] <= as_of
        and (not row.get("effective_to") or row["effective_to"] >= as_of)
    ]

    if len(active_rows) > 1:
        raise ValueError(
            f"Overlapping assignments for {employee_id} on {as_of}"
        )

    return active_rows[0] if active_rows else None


def is_overtime_eligible(
    assignments: list[dict[str, str]],
    roles: list[dict[str, str]],
    employee_id: str,
    as_of: str,
) -> bool:
    """Check overtime eligibility for the employee's active role."""
    assignment = select_active_assignment(assignments, employee_id, as_of)
    if assignment is None:
        return False

    role_id = assignment["role_id"]
    matching_roles = [role for role in roles if role["role_id"] == role_id]

    if len(matching_roles) != 1:
        raise ValueError(f"Expected one role record for {role_id}")

    return matching_roles[0]["overtime_eligible"].strip().upper() == "Y"
