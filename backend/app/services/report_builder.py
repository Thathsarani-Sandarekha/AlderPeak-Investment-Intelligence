"""Evidence-grounded report assembled only from authoritative Python tool outputs."""
from app.services.deal_scoring import score_deal


def _currency(value: float) -> str:
    amount = float(value)
    return f"-${abs(amount):,.2f}" if amount < 0 else f"${amount:,.2f}"


def verified_executive_summary(state: dict) -> str:
    """Use verified finance and market fields; never invent facts in model prose.

    The optional LLM can advise on planning and produce audit-trail commentary,
    but cannot supply numerical claims in the official screening summary.
    """
    financial = state["financial_analysis"]["metrics"]
    market = state["market_analysis"]
    risk = state["risk_analysis"]
    rent = float(state["financial_inputs"]["monthly_rent"])
    median = market.get("rent_median")
    if median is None:
        comparison = "Comparable rental evidence is insufficient to confirm the modeled rent."
    else:
        median = float(median)
        delta = rent - median
        if abs(delta) < 0.005:
            relation = "matches"
            comparison = (f"Modeled rent ${rent:,.0f}/month {relation} the synthetic comparable "
                          f"median of ${median:,.0f}/month.")
        else:
            relation = "above" if delta > 0 else "below"
            comparison = (f"Modeled rent ${rent:,.0f}/month is ${abs(delta):,.0f}/month "
                          f"{relation} the synthetic comparable median of ${median:,.0f}/month.")
    cash_flow = float(financial["annual_cash_flow"])
    downside = (risk.get("downside_scenario") or {}).get("annual_cash_flow")
    summary = comparison + f" Modeled annual cash flow is {_currency(cash_flow)}."
    if downside is not None:
        summary += f" The downside scenario produces annual cash flow of {_currency(float(downside))}."
    codes = list(risk.get("risk_codes") or [])
    if codes:
        summary += " Flagged risks: " + ", ".join(code.replace("_", " ").lower() for code in codes) + "."
    if state.get("reconciliation", {}).get("human_escalation_required"):
        summary += " Unresolved evidence discrepancies require independent human verification."
    else:
        summary += " Human review remains required before any investment decision."
    return summary


def build_draft_report(state: dict) -> dict:
    market = state["market_analysis"]
    financial = state["financial_analysis"]
    risk = state["risk_analysis"]
    property_analysis = state["property_analysis"]
    score = score_deal(financial, market, risk)
    high_risks = [finding["code"] for finding in risk["findings"] if finding["severity"] == "high"]
    evidence_review = state.get("reconciliation")
    if market["comparable_count"] < 3:
        decision = "insufficient_evidence"
    elif evidence_review and evidence_review["human_escalation_required"]:
        decision = "requires_further_review"
    elif high_risks:
        decision = "requires_further_review"
    else:
        decision = "human_review_required"
    claimed = state.get("evidence_claims") or []
    return {
        "due_diligence": evidence_review,
        "report_type": "residential_investment_screening_draft",
        "status": "draft_pending_human_review",
        "recommendation": decision,
        "property_id": property_analysis["facts"]["id"],
        "property": property_analysis["facts"],
        "market": market, "financial": financial["metrics"], "risk": risk,
        "score": score, "summary": verified_executive_summary(state),
        "agent_plan": state["analysis_plan"],
        "evidence_ids": sorted(set(property_analysis["evidence_ids"] + market["comparable_ids"] +
                                   [claim["source_id"] for claim in claimed])),
        "limitations": ["Synthetic or user-provided data; no live MLS access or verified appraisal.",
                        "First-year pre-tax projection; not actual investment returns.",
                        "Preliminary screening only; reviewer approval is local-demo attestation, not a property-purchase authorization."],
    }
