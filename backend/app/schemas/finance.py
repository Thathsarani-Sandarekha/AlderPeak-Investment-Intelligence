"""Strict contracts for auditable first-year rental underwriting."""
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field

Money = Decimal
Percent = Decimal

class FinancialInputs(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    purchase_price: Money = Field(gt=0, max_digits=14, decimal_places=2)
    monthly_rent: Money = Field(ge=0, max_digits=14, decimal_places=2)
    other_monthly_income: Money = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    vacancy_pct: Percent = Field(default=Decimal("5"), ge=0, le=100, max_digits=5, decimal_places=2)
    annual_property_tax: Money = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    annual_insurance: Money = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    annual_maintenance: Money = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    property_management_pct: Percent = Field(default=Decimal("8"), ge=0, le=100, max_digits=5, decimal_places=2)
    monthly_hoa: Money = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    monthly_owner_utilities: Money = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    annual_other_operating_expenses: Money = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    annual_capex_reserve: Money = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    down_payment_pct: Percent = Field(default=Decimal("25"), ge=0, le=100, max_digits=5, decimal_places=2)
    annual_interest_rate_pct: Percent = Field(default=Decimal("6.75"), ge=0, le=100, max_digits=5, decimal_places=2)
    loan_term_years: int = Field(default=30, ge=1, le=50)
    closing_costs: Money = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    upfront_renovation: Money = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    initial_cash_reserve: Money = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)


class FinancialMetrics(BaseModel):
    """Rounded display values; internal computations use Decimal until output."""
    potential_annual_rent: float
    vacancy_loss: float
    effective_gross_income: float
    property_management_expense: float
    total_operating_expenses: float
    net_operating_income: float
    cap_rate_pct: float
    loan_amount: float
    monthly_debt_service: float
    annual_debt_service: float
    annual_capex_reserve: float
    annual_cash_flow: float
    monthly_cash_flow: float
    initial_cash_invested: float
    cash_on_cash_pct: float | None
    dscr: float | None
    warning_codes: list[str]
