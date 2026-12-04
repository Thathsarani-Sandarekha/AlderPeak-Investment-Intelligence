from decimal import Decimal
import pytest
from pydantic import ValidationError
from app.schemas.finance import FinancialInputs
from app.services.calculator import calculate_financials, mortgage_payment

BASE = dict(purchase_price="320000", monthly_rent="2400", vacancy_pct="5",
            annual_property_tax="6400", annual_insurance="2100", annual_maintenance="2400",
            property_management_pct="8", annual_capex_reserve="1800", down_payment_pct="25",
            annual_interest_rate_pct="6.75", loan_term_years=30,
            closing_costs="9000", upfront_renovation="5000")

def test_noi_ignores_debt_service_and_capex():
    m = calculate_financials(FinancialInputs(**BASE))
    # 28,800 rent less 1,440 vacancy, less (6,400 + 2,100 + 2,400 + 2,188.80) expenses
    assert m.potential_annual_rent == 28800
    assert m.vacancy_loss == 1440
    assert m.effective_gross_income == 27360
    assert m.property_management_expense == 2188.80
    assert m.total_operating_expenses == 13088.80
    assert m.net_operating_income == 14271.20
    assert m.cap_rate_pct == 4.46


def test_financing_and_cash_flow_invariants():
    m = calculate_financials(FinancialInputs(**BASE))
    assert m.loan_amount == 240000
    assert m.initial_cash_invested == 94000
    assert m.annual_cash_flow == pytest.approx(m.net_operating_income - m.annual_debt_service - 1800, abs=0.02)
    assert m.monthly_cash_flow == pytest.approx(m.annual_cash_flow / 12, abs=0.02)
    assert "NEGATIVE_CASH_FLOW" in m.warning_codes


def test_all_cash_has_no_debt_or_dscr():
    m = calculate_financials(FinancialInputs(**{**BASE, "down_payment_pct": "100"}))
    assert m.monthly_debt_service == 0
    assert m.annual_debt_service == 0
    assert m.dscr is None
    assert m.cash_on_cash_pct is not None


def test_zero_interest_amortization():
    assert mortgage_payment(Decimal("120000"), Decimal("0"), 120) == Decimal("1000")


def test_zero_initial_cash_undefined_coc():
    m = calculate_financials(FinancialInputs(**{
        **BASE, "down_payment_pct": 0, "closing_costs": 0, "upfront_renovation": 0
    }))
    assert m.initial_cash_invested == 0
    assert m.cash_on_cash_pct is None

@pytest.mark.parametrize("field,value", [
    ("purchase_price", 0), ("vacancy_pct", 120), ("annual_insurance", -1),
    ("down_payment_pct", -10), ("loan_term_years", 0),
])
def test_reject_invalid_financial_inputs(field, value):
    with pytest.raises(ValidationError):
        FinancialInputs(**{**BASE, field: value})


def test_reject_unexpected_financial_input():
    with pytest.raises(ValidationError):
        FinancialInputs(**{**BASE, "agent_generated_purchase": True})

@pytest.mark.parametrize("field,value", [
    ("monthly_rent", "NaN"), ("purchase_price", "Infinity"),
    ("monthly_rent", "1E+200"), ("annual_insurance", "10.123"),
    ("vacancy_pct", "99.999"),
])
def test_reject_nonfinite_or_unreasonable_precision(field, value):
    with pytest.raises(ValidationError):
        FinancialInputs(**{**BASE, field: value})


def test_hundred_pct_vacancy_and_negative_noi_flags():
    m = calculate_financials(FinancialInputs(**{**BASE, "vacancy_pct": "100"}))
    assert m.effective_gross_income == 0
    assert m.net_operating_income < 0
    assert "NEGATIVE_NOI" in m.warning_codes


def test_identical_inputs_produce_identical_financial_output():
    a = FinancialInputs(**BASE)
    assert calculate_financials(a) == calculate_financials(a)
