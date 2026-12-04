"""Deterministic evidence challenger and bounded reconciliation policies.

This is a synthetic/demo screening workflow, not a verification service. A
user-entered claim is *never* treated as authenticated documentation.
"""
from __future__ import annotations

from decimal import Decimal
from app.schemas.finance import FinancialInputs
from app.services.calculator import calculate_financials
from app.services.market_evidence import audit_market_evidence


MATERIAL_PREMIUM = Decimal("0.25")
MATERIAL_REPAIR_SHARE = Decimal("0.05")


def _number(value: object) -> Decimal:
    return Decimal(str(value))


def _scenario(label: str, inputs: FinancialInputs) -> dict:
    metrics = calculate_financials(inputs).model_dump(mode="json")
    return {
        "label": label,
        "monthly_rent": float(inputs.monthly_rent),
        "upfront_renovation": float(inputs.upfront_renovation),
        "annual_cash_flow": metrics["annual_cash_flow"],
        "cash_on_cash_pct": metrics["cash_on_cash_pct"],
        "dscr": metrics["dscr"],
        "cap_rate_pct": metrics["cap_rate_pct"],
    }


def challenge_evidence(state: dict) -> dict:
    """Challenge underwriting assumptions using linked, but unverified evidence.

    Inputs are the original property/market snapshots and the immutable
    underwriting snapshot. No LLM can change arithmetic or assert provenance.
    """
    market = state["market_analysis"]
    prop = state["property_analysis"]
    inputs = FinancialInputs.model_validate(state["financial_inputs"])
    claims = state.get("evidence_claims") or []
    evidence_ids = market.get("comparable_ids") or []
    findings: list[dict] = []
    requested: list[str] = []

    def flag(code: str, severity: str, message: str, ids: list[str], review_area: str):
        findings.append({"code": code, "severity": severity, "message": message,
                         "evidence_ids": sorted(set(ids)), "review_area": review_area,
                         "status": "unresolved"})
        if review_area not in requested:
            requested.append(review_area)

    audit = audit_market_evidence(state["property_record"], state["comparables"], market)
    median = market.get("rent_median") if audit["supported"] else None
    if not audit["supported"]:
        flag("MARKET_EVIDENCE_GAP", "high",
             "Insufficient or inconsistent comparable evidence: " + ", ".join(audit["reasons"]) + ".",
             evidence_ids, "market")
    else:
        supported = _number(median)
        rent = inputs.monthly_rent
        if rent > supported * (1 + MATERIAL_PREMIUM):
            flag("UNDERWRITTEN_RENT_CONFLICT", "high",
                 "Underwritten monthly rent exceeds the synthetic comparable median by more than 25%.",
                 evidence_ids + prop.get("evidence_ids", []), "market")
        listed = prop.get("facts", {}).get("estimated_monthly_rent")
        if listed is not None and _number(listed) > supported * (1 + MATERIAL_PREMIUM):
            flag("LISTING_RENT_CONFLICT", "high",
                 "Listing rent exceeds comparable-supported rent by more than 25%.",
                 evidence_ids + prop.get("evidence_ids", []), "property")

    for claim in claims:
        source_id = claim["source_id"]
        amount = _number(claim["amount"])
        kind = claim["kind"]
        if kind == "lease_monthly_rent":
            if not median:
                # One evidence-gap issue is sufficient, but claim is retained.
                continue
            if amount > _number(median) * (1 + MATERIAL_PREMIUM):
                flag("LEASE_VS_MARKET_RENT", "high",
                     "User-entered lease claim exceeds the synthetic comparable median by more than 25%; "
                     "the lease has not been independently authenticated.",
                     [source_id] + evidence_ids, "market")
            elif amount != inputs.monthly_rent:
                flag("LEASE_VS_UNDERWRITING", "medium",
                     "User-entered lease rent and underwriting rent are not equal; confirm which is applicable.",
                     [source_id] + prop.get("evidence_ids", []), "property")
        elif kind == "inspection_repair_cost":
            if amount > max(inputs.upfront_renovation, inputs.purchase_price * MATERIAL_REPAIR_SHARE):
                flag("REPAIR_BUDGET_CONFLICT", "high",
                     "User-entered inspection repair estimate exceeds both the modeled upfront renovation "
                     "budget and five percent of purchase price; obtain a verified quote.",
                     [source_id] + prop.get("evidence_ids", []), "property")

    scenarios = [_scenario("underwritten_assumptions", inputs)]
    if median is not None and audit["supported"]:
        supported_inputs = inputs.model_copy(update={"monthly_rent": _number(median)})
        scenarios.append(_scenario("comparable_supported_rent", supported_inputs))
    repair_claims = [c for c in claims if c["kind"] == "inspection_repair_cost"]
    if repair_claims:
        # Highest unverified estimate is an illustrative exposure, not confirmed repairs.
        cost = max(_number(c["amount"]) for c in repair_claims)
        if cost > inputs.upfront_renovation:
            scenarios.append(_scenario("inspection_repair_exposure", inputs.model_copy(
                update={"upfront_renovation": cost})))
    return {
        "status": "conflicts_found" if findings else "no_material_conflict",
        "conflicts": findings,
        "requested_review_areas": requested,
        "scenarios": scenarios,
        "market_audit": audit,
        "source_notice": "Synthetic comparables and manually entered claims; no lease or inspection document was authenticated.",
    }


def reconcile(challenge: dict, checks: dict) -> dict:
    """Never auto-clear a material finding using the same evidence twice."""
    conflicts = challenge.get("conflicts", [])
    return {
        "status": "unresolved_requires_human_review" if conflicts else "no_material_conflict",
        "human_escalation_required": bool(conflicts),
        "conflicts": conflicts,
        "scenarios": challenge.get("scenarios", []),
        "market_audit": challenge.get("market_audit"),
        "rechecks": checks,
        "requested_review_areas": challenge.get("requested_review_areas", []),
        "review_instructions": (
            "Obtain authenticated lease, current comparable evidence and/or a contractor quote; "
            "record the resolution rationale before approving the screening report."
            if conflicts else "Standard human screening review remains required."
        ),
        "source_notice": challenge.get("source_notice", ""),
    }
