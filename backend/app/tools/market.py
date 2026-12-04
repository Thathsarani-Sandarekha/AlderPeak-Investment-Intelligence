"""Market tool: tool-based relevance selection; no live MLS or market claims."""
from decimal import Decimal
from statistics import median


def assess_comparables(property_data: dict, comparable_data: list[dict], monthly_rent: Decimal) -> dict:
    beds = property_data["bedrooms"]
    size = property_data["interior_sqft"]
    city = property_data["city"].casefold().strip()
    state = property_data["state"].casefold().strip()
    relevant = [c for c in comparable_data
                if c["bedrooms"] == beds
                and abs(c["interior_sqft"] - size) / size <= 0.30
                and c["location"].casefold().strip().startswith(city + ",")
                and state in [part.strip() for part in c["location"].casefold().split(",")]]
    relevant.sort(key=lambda c: (abs(c["interior_sqft"] - size), c["id"]))
    selected = relevant[:10]
    warnings = []
    if len(selected) < 3:
        warnings.append("INSUFFICIENT_RENTAL_COMPARABLES")
    if not selected:
        return {"status": "insufficient_evidence", "comparable_ids": [], "comparable_count": 0,
                "rent_min": None, "rent_median": None, "rent_max": None,
                "assumed_rent": float(monthly_rent), "rent_premium_pct": None,
                "warnings": warnings, "evidence_label": "No supported rent estimate"}
    rents = [Decimal(str(c["monthly_rent"])) for c in selected]
    mid = Decimal(str(median(rents)))
    max_rent = max(rents)
    if monthly_rent > max_rent * Decimal("1.10"):
        warnings.append("RENT_ABOVE_COMPARABLE_RANGE")
    if mid > 0 and monthly_rent > mid * Decimal("1.25"):
        warnings.append("MATERIAL_RENT_PREMIUM")
    return {
        "status": "complete" if len(selected) >= 3 else "limited_evidence",
        "comparable_ids": [c["id"] for c in selected], "comparable_count": len(selected),
        "rent_min": float(min(rents)), "rent_median": float(mid), "rent_max": float(max_rent),
        "assumed_rent": float(monthly_rent),
        "rent_premium_pct": round(float((monthly_rent / mid - 1) * 100), 2) if mid else None,
        "warnings": warnings, "evidence_label": "Synthetic examples only; not verified market rental observations",
    }
