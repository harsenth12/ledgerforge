from decimal import Decimal

import pytest

from app.services.payroll_service import (
    calculate_earned_fixed,
    calculate_esi_employee,
    calculate_overtime,
    calculate_pf_employee,
    calculate_professional_tax,
    money,
    prorate,
)


def test_money_uses_half_up_rounding():
    assert money("10.125") == Decimal("10.13")


def test_prorate_rounds_to_cents():
    assert prorate(Decimal("9616"), 29, 30) == Decimal("9295.47")


def test_prorate_rejects_invalid_calendar_days():
    with pytest.raises(ValueError):
        prorate(Decimal("1000"), 1, 0)


def test_fixed_components_are_prorated_individually():
    result = calculate_earned_fixed(
        {
            "BASIC": Decimal("9616"),
            "HRA": Decimal("4808"),
        },
        payable_days=29,
        calendar_days=30,
    )
    assert result == {
        "BASIC": Decimal("9295.47"),
        "HRA": Decimal("4647.73"),
    }


def test_employee_pf_respects_wage_ceiling():
    result = calculate_pf_employee(
        basic=Decimal("20000"),
        applicable=True,
        rate_percent=Decimal("12"),
        wage_ceiling=Decimal("15000"),
    )
    assert result == Decimal("1800.00")


def test_pf_is_zero_when_not_applicable():
    assert calculate_pf_employee(
        Decimal("10000"), False, Decimal("12"), Decimal("15000")
    ) == Decimal("0.00")


def test_employee_esi_applies_below_wage_limit():
    result = calculate_esi_employee(
        gross_pay=Decimal("20000"),
        monthly_fixed_gross=Decimal("20000"),
        applicable=True,
        rate_percent=Decimal("0.75"),
        wage_limit=Decimal("21000"),
    )
    assert result == Decimal("150.00")


def test_employee_esi_is_zero_above_wage_limit():
    assert calculate_esi_employee(
        Decimal("22000"),
        Decimal("22000"),
        True,
        Decimal("0.75"),
        Decimal("21000"),
    ) == Decimal("0.00")


def test_professional_tax_threshold():
    assert calculate_professional_tax(
        Decimal("25000"), Decimal("25000"), Decimal("200")
    ) == Decimal("200.00")
    assert calculate_professional_tax(
        Decimal("24999.99"), Decimal("25000"), Decimal("200")
    ) == Decimal("0.00")


def test_overtime_caps_paid_hours():
    result = calculate_overtime(
        monthly_fixed_gross=Decimal("20800"),
        overtime_hours=Decimal("60"),
        eligible=True,
        working_hours_per_month=Decimal("208"),
        multiplier=Decimal("2"),
        monthly_cap_hours=Decimal("50"),
    )
    assert result == Decimal("10000.00")


def test_overtime_is_zero_for_ineligible_role():
    assert calculate_overtime(
        Decimal("20800"),
        Decimal("10"),
        False,
        Decimal("208"),
        Decimal("2"),
        Decimal("50"),
    ) == Decimal("0.00")


def test_income_tax_is_zero_below_rebate_threshold():
    from app.services.payroll_service import calculate_income_tax

    result = calculate_income_tax(
        annual_taxable_income=Decimal("1200000"),
        slabs=[
            {"income_from": Decimal("0"), "income_to": Decimal("400000"), "rate_percent": Decimal("0")},
            {"income_from": Decimal("400000"), "income_to": Decimal("800000"), "rate_percent": Decimal("5")},
            {"income_from": Decimal("800000"), "income_to": Decimal("1200000"), "rate_percent": Decimal("10")},
        ],
        standard_deduction=Decimal("0"),
        rebate_threshold=Decimal("1200000"),
        cess_percent=Decimal("4"),
    )
    assert result == Decimal("0.00")


def test_income_tax_applies_slab_rates_and_cess():
    from app.services.payroll_service import calculate_income_tax

    result = calculate_income_tax(
        annual_taxable_income=Decimal("1300000"),
        slabs=[
            {"income_from": Decimal("0"), "income_to": Decimal("400000"), "rate_percent": Decimal("0")},
            {"income_from": Decimal("400000"), "income_to": Decimal("800000"), "rate_percent": Decimal("5")},
            {"income_from": Decimal("800000"), "income_to": Decimal("1200000"), "rate_percent": Decimal("10")},
            {"income_from": Decimal("1200000"), "income_to": Decimal("1600000"), "rate_percent": Decimal("15")},
        ],
        standard_deduction=Decimal("0"),
        rebate_threshold=Decimal("1200000"),
        cess_percent=Decimal("4"),
    )
    assert result == Decimal("78000.00")



def test_monthly_components_sum_to_fixed_gross():
    from app.services.payroll_service import calculate_monthly_components

    components = calculate_monthly_components(Decimal("30000"))

    assert components["basic"] == Decimal("12000.00")
    assert components["hra"] == Decimal("6000.00")
    assert components["conveyance"] == Decimal("1600.00")
    assert components["medical"] == Decimal("1250.00")
    assert sum(components.values()) == Decimal("30000.00")


def test_monthly_components_for_gross_below_20000():
    from app.services.payroll_service import calculate_monthly_components

    components = calculate_monthly_components(Decimal("18000"))

    assert components["conveyance"] == Decimal("800.00")
    assert components["medical"] == Decimal("0.00")
    assert sum(components.values()) == Decimal("18000.00")


def test_select_active_salary_components():
    from app.services.payroll_service import select_active_salary_components

    rows = [
        {
            "employee_id": "EMP-0002",
            "component_id": "BASIC",
            "component_type": "EARNING",
            "monthly_amount": "12000",
            "effective_from": "2025-04-01",
            "effective_to": "2026-03-31",
        },
        {
            "employee_id": "EMP-0002",
            "component_id": "BASIC",
            "component_type": "EARNING",
            "monthly_amount": "15000",
            "effective_from": "2026-04-01",
            "effective_to": "",
        },
    ]

    result = select_active_salary_components(
        rows, "EMP-0002", "2026-05-01"
    )

    assert result == {"BASIC": Decimal("15000.00")}


def test_payable_days_after_lop():
    from app.services.payroll_service import calculate_payable_days

    assert calculate_payable_days(30, Decimal("2")) == Decimal("28")


def test_payable_days_all_lop():
    from app.services.payroll_service import calculate_payable_days

    assert calculate_payable_days(30, Decimal("30")) == Decimal("0")


def test_payable_days_rejects_invalid_lop():
    from app.services.payroll_service import calculate_payable_days

    with pytest.raises(ValueError):
        calculate_payable_days(30, Decimal("31"))


def test_calculate_lop_days_from_attendance():
    from app.services.payroll_service import calculate_lop_days

    statuses = [
        "PRESENT",
        "WFH",
        "PAID_LEAVE",
        "ABSENT_LOP",
        "UNPAID_LEAVE",
        "HALF_DAY_UNPAID",
    ]

    assert calculate_lop_days(statuses) == Decimal("2.5")


def test_calculate_lop_days_rejects_unknown_status():
    from app.services.payroll_service import calculate_lop_days

    with pytest.raises(ValueError):
        calculate_lop_days(["UNKNOWN_STATUS"])


def test_summarize_attendance():
    from app.services.payroll_service import summarize_attendance

    records = [
        {"status": "PRESENT", "overtime_hours": "2.0"},
        {"status": "WFH", "overtime_hours": "1.5"},
        {"status": "ABSENT_LOP", "overtime_hours": "0"},
        {"status": "HALF_DAY_UNPAID", "overtime_hours": "0"},
        {"status": "PAID_LEAVE", "overtime_hours": "0"},
    ]

    result = summarize_attendance(records)

    assert result["lop_days"] == Decimal("1.5")
    assert result["overtime_hours"] == Decimal("3.5")


def test_calculate_employee_month_basic_payroll():
    from app.services.payroll_service import calculate_employee_month

    result = calculate_employee_month(
        monthly_fixed_gross=Decimal("30000"),
        calendar_days=30,
        lop_days=Decimal("0"),
        overtime_hours=Decimal("0"),
        overtime_eligible=True,
        variable_pay=Decimal("0"),
        pf_applicable=True,
        esi_applicable=True,
        pf_rate=Decimal("12"),
        pf_ceiling=Decimal("15000"),
        esi_rate=Decimal("0.75"),
        esi_limit=Decimal("21000"),
        pt_threshold=Decimal("25000"),
        pt_amount=Decimal("200"),
        ot_working_hours=Decimal("208"),
        ot_multiplier=Decimal("2"),
        ot_cap_hours=Decimal("50"),
    )

    assert result["earned_fixed_pay"] == Decimal("30000.00")
    assert result["gross_pay"] == Decimal("30000.00")
    assert result["pf_employee"] == Decimal("1440.00")
    assert result["esi_employee"] == Decimal("0.00")
    assert result["professional_tax"] == Decimal("200.00")
    assert result["total_deductions"] == Decimal("1640.00")
    assert result["net_pay"] == Decimal("28360.00")


def test_select_active_assignment_by_date():
    from app.services.payroll_service import select_active_assignment

    rows = [
        {
            "employee_id": "EMP-0002",
            "effective_from": "2025-04-01",
            "effective_to": "2025-12-31",
            "role_id": "R007",
            "department_id": "D01",
        },
        {
            "employee_id": "EMP-0002",
            "effective_from": "2026-01-01",
            "effective_to": "",
            "role_id": "R047",
            "department_id": "D08",
        },
    ]

    result = select_active_assignment(rows, "EMP-0002", "2026-05-01")

    assert result is not None
    assert result["role_id"] == "R047"
    assert result["department_id"] == "D08"


def test_select_active_assignment_returns_none_before_joining():
    from app.services.payroll_service import select_active_assignment

    assert select_active_assignment(
        [
            {
                "employee_id": "EMP-0002",
                "effective_from": "2025-04-01",
                "effective_to": "",
                "role_id": "R047",
                "department_id": "D08",
            }
        ],
        "EMP-0002",
        "2025-03-31",
    ) is None


def test_overtime_eligibility_uses_active_role():
    from app.services.payroll_service import is_overtime_eligible

    assignments = [
        {
            "employee_id": "EMP-0002",
            "effective_from": "2025-04-01",
            "effective_to": "",
            "role_id": "R047",
        }
    ]
    roles = [
        {"role_id": "R047", "overtime_eligible": "Y"},
    ]

    assert is_overtime_eligible(
        assignments, roles, "EMP-0002", "2026-05-01"
    ) is True


def test_overtime_eligibility_is_false_for_ineligible_role():
    from app.services.payroll_service import is_overtime_eligible

    assignments = [
        {
            "employee_id": "EMP-0002",
            "effective_from": "2025-04-01",
            "effective_to": "",
            "role_id": "R047",
        }
    ]
    roles = [
        {"role_id": "R047", "overtime_eligible": "N"},
    ]

    assert is_overtime_eligible(
        assignments, roles, "EMP-0002", "2026-05-01"
    ) is False


def test_salary_selection_ignores_non_earning_components():
    from app.services.payroll_service import select_active_salary_components

    rows = [
        {
            "employee_id": "EMP-0002",
            "component_id": "BASIC",
            "component_type": "EARNING",
            "monthly_amount": "12000",
            "effective_from": "2025-04-01",
            "effective_to": "",
        },
        {
            "employee_id": "EMP-0002",
            "component_id": "PF_EE",
            "component_type": "DEDUCTION",
            "monthly_amount": "1440",
            "effective_from": "2025-04-01",
            "effective_to": "",
        },
    ]

    result = select_active_salary_components(
        rows, "EMP-0002", "2025-04-30"
    )

    assert result == {"BASIC": Decimal("12000.00")}

def test_income_tax_marginal_relief_caps_tax_at_excess_over_rebate_threshold():
    from app.services.payroll_service import calculate_income_tax

    result = calculate_income_tax(
        annual_taxable_income=Decimal("1210000"),
        slabs=[
            {"income_from": Decimal("0"), "income_to": Decimal("400000"), "rate_percent": Decimal("0")},
            {"income_from": Decimal("400000"), "income_to": Decimal("800000"), "rate_percent": Decimal("5")},
            {"income_from": Decimal("800000"), "income_to": Decimal("1200000"), "rate_percent": Decimal("10")},
            {"income_from": Decimal("1200000"), "income_to": Decimal("1600000"), "rate_percent": Decimal("15")},
            {"income_from": Decimal("1600000"), "income_to": None, "rate_percent": Decimal("20")},
        ],
        standard_deduction=Decimal("0"),
        rebate_threshold=Decimal("1200000"),
        cess_percent=Decimal("4"),
    )

    assert result == Decimal("10000.00")
