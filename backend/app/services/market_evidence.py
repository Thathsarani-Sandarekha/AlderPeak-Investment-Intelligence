"""Conservative audit of synthetic rental comparables and selected evidence.

The audit is a deterministic safety control, not an independent market appraisal.
It runs independently of LLM reasoning and applies the same checks to every screening.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from statistics import median


def _positive(value: object) -> Decimal | None:
    try:
        result = Decimal(str(value))
        return result if result.is_finite() and result > 0 else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _relevant(property_record: dict, comp: dict) -> bool:
    """Match the production selector's city/state/bedroom/size constraints."""
    try:
        size = _positive(property_record.get("interior_sqft"))
        comp_size = _positive(comp.get("interior_sqft"))
        if size is None or comp_size is None:
            return False
        location = str(comp.get("location") or "").casefold().strip()
        city = str(property_record.get("city") or "").casefold().strip()
        state = str(property_record.get("state") or "").casefold().strip()
        return (bool(city and state)
                and comp.get("bedrooms") == property_record.get("bedrooms")
                and abs(comp_size - size) / size <= Decimal("0.30")
                and location.startswith(city + ",")
                and state in {part.strip() for part in location.split(",")}
                and _positive(comp.get("monthly_rent")) is not None)
    except (ValueError, TypeError, ArithmeticError):
        return False


def audit_market_evidence(property_record: dict, comparables: list[dict], market: dict) -> dict:
    """Confirm the market tool selected >=3 distinct relevant comparables.

    Checks raw records, IDs, count and median for internal consistency. This
    intentionally cannot authenticate third-party listings or rental prices.
    """
    comparables = comparables or []
    ids = [str(x) for x in market.get("comparable_ids", []) if x is not None]
    counts = {}
    for comp in comparables:
        key = str(comp.get("id", ""))
        if key:
            counts[key] = counts.get(key, 0) + 1
    available = {str(c.get("id")): c for c in comparables if c.get("id") is not None}
    relevant = [c for c in comparables if _relevant(property_record, c)]
    verified_selected = [available[id_] for id_ in ids
                         if counts.get(id_, 0) == 1 and id_ in available
                         and _relevant(property_record, available[id_])]
    reasons: list[str] = []
    def reason(text: str) -> None:
        if text not in reasons:
            reasons.append(text)
    if len({str(c.get("id")) for c in relevant}) < 3:
        reason("FEWER_THAN_THREE_RELEVANT_COMPARABLES")
    if len(ids) != len(set(ids)):
        reason("DUPLICATE_SELECTED_IDS")
    if len(verified_selected) != len(ids):
        reason("INVALID_OR_IRRELEVANT_SELECTED_COMPARABLES")
    if len(verified_selected) < 3:
        reason("FEWER_THAN_THREE_VALID_SELECTED_COMPARABLES")
    try:
        reported_count = int(market.get("comparable_count"))
    except (ValueError, TypeError):
        reported_count = -1
    if reported_count != len(ids):
        reason("SELECTED_COUNT_MISMATCH")
    reported_median = _positive(market.get("rent_median"))
    if reported_median is None:
        reason("MISSING_VALID_RENT_MEDIAN")
    elif verified_selected:
        check_median = median([_positive(c["monthly_rent"]) for c in verified_selected])
        if abs(check_median - reported_median) > Decimal("0.01"):
            reason("SELECTED_MEDIAN_MISMATCH")
    supported = not reasons
    return {
        "status": "supported_synthetic" if supported else "insufficient_evidence",
        "supported": supported,
        "human_escalation_required": not supported,
        "conflict_codes": [] if supported else ["MARKET_EVIDENCE_GAP"],
        "reasons": reasons,
        "selected_comparable_ids": ids,
        "relevant_source_count": len({str(c.get("id")) for c in relevant}),
        "valid_selected_count": len(verified_selected),
        "rent_median": float(reported_median) if supported else None,
        "source_notice": "Synthetic property and comparables; relevance does not authenticate market prices.",
    }
