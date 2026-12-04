"""Deterministic risk rules and downside scenario from the financial calculator."""
from decimal import Decimal
from app.schemas.finance import FinancialInputs
from app.services.calculator import calculate_financials


def assess_risks(inputs: FinancialInputs, financial: dict, market: dict, property_result: dict) -> dict:
    metrics = financial["metrics"]
    findings = []
    def add(code: str, severity: str, message: str, evidence: list[str]):
        findings.append({"code": code, "severity": severity, "message": message, "evidence_ids": evidence})
    if metrics["annual_cash_flow"] < 0:
        add("NEGATIVE_CASH_FLOW", "high", "Annual cash flow is below zero after debt service and capital reserve.", ["financial-tool"])
    if metrics["dscr"] is not None and metrics["dscr"] < 1.2:
        add("LOW_DSCR", "high", "Debt service coverage is below the illustrative 1.20 screening threshold.", ["financial-tool"])
    if "RENT_ABOVE_COMPARABLE_RANGE" in market["warnings"]:
        add("UNSUPPORTED_RENT_PREMIUM", "high", "Assumed rent exceeds the highest selected comparable by more than 10%.", market["comparable_ids"])
    if market["comparable_count"] < 3:
        add("INSUFFICIENT_RENT_EVIDENCE", "high", "Fewer than three relevant rental comparables were available.", market["comparable_ids"])
    if "PURCHASE_PRICE_DIFFERS_FROM_LISTING" in property_result["warnings"]:
        add("PRICE_INPUT_DISCREPANCY", "medium", "Underwriting price is different from the submitted property asking price.", property_result["evidence_ids"])
    if "RENT_ASSUMPTION_DIFFERS_FROM_LISTING" in property_result["warnings"]:
        add("RENT_INPUT_DISCREPANCY", "medium", "Underwriting rent differs from the illustrative listing rent.", property_result["evidence_ids"])
    stressed = inputs.model_copy(update={
        "monthly_rent": (inputs.monthly_rent * Decimal("0.90")).quantize(Decimal("0.01")),
        "vacancy_pct": min(Decimal("100"), inputs.vacancy_pct + Decimal("5")),
    })
    downside = calculate_financials(stressed)
    if downside.annual_cash_flow < 0:
        add("DOWNSIDE_NEGATIVE_CASH_FLOW", "medium", "Cash flow turns or stays negative in the defined downside scenario.", ["downside-financial-tool"])
    if any(w in market["warnings"] for w in ("INSUFFICIENT_RENTAL_COMPARABLES",)):
        add("DATA_QUALITY", "medium", "Comparable evidence is insufficient for a supported market-rent estimate.", market["comparable_ids"])
    return {
        "status": "complete", "findings": findings,
        "downside_scenario": {"rent_multiplier": 0.90, "vacancy_increase_points": 5,
                              "monthly_rent": float(stressed.monthly_rent),
                              "vacancy_pct": float(stressed.vacancy_pct),
                              "annual_cash_flow": downside.annual_cash_flow,
                              "dscr": downside.dscr},
        "risk_codes": [finding["code"] for finding in findings],
    }
