"""Read-only, deterministic what-if analysis of analyst rent vs. comparable median.

This intentionally DOES NOT mutate inputs, save a report, or invoke an LLM. The
market evidence is synthetic/user-provided and must never be called verified MLS.
"""
from decimal import Decimal

from app.tools.finance import run_financial_tool
from app.tools.market import assess_comparables
from app.tools.property import inspect_property
from app.tools.risk import assess_risks
from app.schemas.finance import FinancialInputs
from app.services.deal_scoring import score_deal


def _scenario(label: str, rent: Decimal, property_data: dict, comps: list[dict],
              original: FinancialInputs) -> dict:
    inputs = original.model_copy(update={"monthly_rent": rent})
    # Use the shared deterministic financial and market tools.
    market = assess_comparables(property_data, comps, rent)
    property_result = inspect_property(property_data, inputs.model_dump(mode="json"))
    financial = run_financial_tool(inputs)
    risk = assess_risks(inputs, financial, market, property_result)
    score = score_deal(financial, market, risk)
    return {
        "label": label,
        "monthly_rent": float(rent),
        "financial_metrics": financial["metrics"],
        "deal_score": score["score"],
        "score_status": score["status"],
        "risk_findings": risk["findings"],
        "downside_cash_flow": risk["downside_scenario"]["annual_cash_flow"],
    }


def compare_rent_scenarios(property_data: dict, comparable_data: list[dict],
                           financial_inputs: FinancialInputs) -> dict:
    """Compare the original input against the relevant-comparable median.

    Fewer than 3 relevant comparable observations means there is no defensible
    median scenario to show: keep analyst results, mark comparison unavailable.
    """
    market = assess_comparables(property_data, comparable_data, financial_inputs.monthly_rent)
    analyst = _scenario("Analyst assumption", financial_inputs.monthly_rent,
                        property_data, comparable_data, financial_inputs)
    response = {
        "status": "complete" if market["comparable_count"] >= 3 else "insufficient_evidence",
        "reference_type": "synthetic_or_user_provided_comparable_median",
        "source_notice": "Comparable inputs are synthetic or user-provided; not verified MLS or live market rents.",
        "comparable_ids": market["comparable_ids"],
        "comparable_count": market["comparable_count"],
        "analyst": analyst,
        "comparable_median": None,
        "delta": None,
        "reason": None,
    }
    if market["comparable_count"] < 3 or market["rent_median"] is None:
        response["reason"] = "At least three relevant rental comparables are required for a comparable-median scenario."
        return response
    median = Decimal(str(market["rent_median"]))
    comparable_scenario = _scenario("Comparable median (synthetic)", median,
                                    property_data, comparable_data, financial_inputs)
    response["comparable_median"] = comparable_scenario
    response["delta"] = {
        "monthly_rent": round(analyst["monthly_rent"] - comparable_scenario["monthly_rent"], 2),
        "annual_cash_flow": round(
            analyst["financial_metrics"]["annual_cash_flow"] -
            comparable_scenario["financial_metrics"]["annual_cash_flow"], 2),
        "deal_score": round(analyst["deal_score"] - comparable_scenario["deal_score"], 1)
        if analyst["deal_score"] is not None and comparable_scenario["deal_score"] is not None else None,
    }
    return response
