"""Illustrative, fully deterministic score; never an investment recommendation."""

WEIGHTS = {"cash_on_cash": 30, "debt_coverage": 25, "market_support": 20,
           "downside_resilience": 15, "evidence_confidence": 10}


def _bounded(value: float) -> float:
    return max(0.0, min(100.0, value))


def score_deal(financial: dict, market: dict, risk: dict) -> dict:
    # If there is no comparable evidence, a numerical score could mislead users.
    if market["comparable_count"] < 3:
        return {"score": None, "weights": WEIGHTS, "subscores": {},
                "status": "insufficient_evidence", "reason": "At least 3 relevant comparables required"}
    metrics = financial["metrics"]
    coc = metrics["cash_on_cash_pct"]
    dscr = metrics["dscr"]
    rent_premium = max(0.0, market.get("rent_premium_pct") or 0.0)
    market_support = _bounded(100.0 - max(0.0, rent_premium - 10) * (100 / 30))
    downside_cash = risk["downside_scenario"]["annual_cash_flow"]
    factors = {
        "cash_on_cash": _bounded(((coc or 0) + 5) / 15 * 100) if coc is not None else 0.0,
        "debt_coverage": _bounded(((dscr or 0) - 1) / 0.5 * 100) if dscr is not None else 0.0,
        "market_support": market_support,
        "downside_resilience": _bounded((downside_cash + 5000) / 15000 * 100),
        # All demo sources are synthetic or user supplied, never verified MLS data.
        "evidence_confidence": 40.0,
    }
    score = round(sum(factors[k] * v / 100 for k, v in WEIGHTS.items()), 1)
    return {"score": score, "weights": WEIGHTS,
            "subscores": {k: round(v, 1) for k, v in factors.items()},
            "status": "illustrative", "reason": "Uncalibrated screening score on synthetic evidence"}
