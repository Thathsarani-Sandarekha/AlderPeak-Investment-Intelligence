"""Deterministic rental cash-flow calculations. No LLM or market-data access."""
from decimal import Decimal, ROUND_HALF_UP, localcontext

from app.schemas.finance import FinancialInputs, FinancialMetrics

ONE = Decimal("1")
HUNDRED = Decimal("100")
TWELVE = Decimal("12")
CENT = Decimal("0.01")


def rounded(value: Decimal) -> float:
    """Only round when serializing presentation results."""
    return float(value.quantize(CENT, rounding=ROUND_HALF_UP))


def mortgage_payment(principal: Decimal, annual_rate_pct: Decimal, months: int) -> Decimal:
    """Monthly principal + interest for fixed-rate fully amortizing loans."""
    if principal <= 0:
        return Decimal("0")
    if months <= 0:
        raise ValueError("months must be positive")
    with localcontext() as ctx:
        ctx.prec = 40
        rate = annual_rate_pct / (HUNDRED * TWELVE)
        if rate == 0:
            return principal / Decimal(months)
        factor = (ONE + rate) ** months
        return principal * rate * factor / (factor - ONE)


def calculate_financials(inputs: FinancialInputs) -> FinancialMetrics:
    """Pre-tax year-one analysis. Capital reserve is below NOI, never double-counted."""
    with localcontext() as ctx:
        ctx.prec = 40
        potential_rent = inputs.monthly_rent * TWELVE
        vacancy_loss = potential_rent * inputs.vacancy_pct / HUNDRED
        effective_rental_income = potential_rent - vacancy_loss
        other_annual_income = inputs.other_monthly_income * TWELVE
        effective_gross_income = effective_rental_income + other_annual_income
        management = effective_rental_income * inputs.property_management_pct / HUNDRED
        operating_expenses = (
            inputs.annual_property_tax + inputs.annual_insurance
            + inputs.annual_maintenance + management
            + (inputs.monthly_hoa + inputs.monthly_owner_utilities) * TWELVE
            + inputs.annual_other_operating_expenses
        )
        noi = effective_gross_income - operating_expenses
        cap_rate = noi / inputs.purchase_price * HUNDRED
        down_payment = inputs.purchase_price * inputs.down_payment_pct / HUNDRED
        loan_amount = inputs.purchase_price - down_payment
        monthly_debt = mortgage_payment(
            loan_amount, inputs.annual_interest_rate_pct, inputs.loan_term_years * 12
        )
        annual_debt = monthly_debt * TWELVE
        annual_cash_flow = noi - annual_debt - inputs.annual_capex_reserve
        initial_cash = (
            down_payment + inputs.closing_costs + inputs.upfront_renovation
            + inputs.initial_cash_reserve
        )
        coc = annual_cash_flow / initial_cash * HUNDRED if initial_cash > 0 else None
        dscr = noi / annual_debt if annual_debt > 0 else None
        flags = []
        if annual_cash_flow < 0:
            flags.append("NEGATIVE_CASH_FLOW")
        if noi < 0:
            flags.append("NEGATIVE_NOI")
        if dscr is not None and dscr < Decimal("1.20"):
            flags.append("LOW_DSCR_PREVIEW")
        return FinancialMetrics(
            potential_annual_rent=rounded(potential_rent),
            vacancy_loss=rounded(vacancy_loss),
            effective_gross_income=rounded(effective_gross_income),
            property_management_expense=rounded(management),
            total_operating_expenses=rounded(operating_expenses),
            net_operating_income=rounded(noi),
            cap_rate_pct=rounded(cap_rate),
            loan_amount=rounded(loan_amount),
            monthly_debt_service=rounded(monthly_debt),
            annual_debt_service=rounded(annual_debt),
            annual_capex_reserve=rounded(inputs.annual_capex_reserve),
            annual_cash_flow=rounded(annual_cash_flow),
            monthly_cash_flow=rounded(annual_cash_flow / TWELVE),
            initial_cash_invested=rounded(initial_cash),
            cash_on_cash_pct=rounded(coc) if coc is not None else None,
            dscr=rounded(dscr) if dscr is not None else None,
            warning_codes=flags,
        )
