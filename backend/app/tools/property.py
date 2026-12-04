"""Property tool: validate the stored, provenance-labelled listing snapshot."""
from decimal import Decimal


def inspect_property(property_data: dict, financial_data: dict) -> dict:
    fields = {k: property_data.get(k) for k in (
        "id", "title", "city", "state", "country", "property_type",
        "bedrooms", "bathrooms", "interior_sqft", "asking_price",
        "estimated_monthly_rent", "source_type", "source_label", "source_date",
    )}
    warnings = []
    if Decimal(str(financial_data["purchase_price"])) != Decimal(str(property_data["asking_price"])):
        warnings.append("PURCHASE_PRICE_DIFFERS_FROM_LISTING")
    listed_rent = property_data.get("estimated_monthly_rent")
    if listed_rent is not None and Decimal(str(financial_data["monthly_rent"])) != Decimal(str(listed_rent)):
        warnings.append("RENT_ASSUMPTION_DIFFERS_FROM_LISTING")
    if property_data.get("source_type") == "synthetic":
        warnings.append("SYNTHETIC_PROPERTY_EVIDENCE")
    return {"facts": fields, "evidence_ids": [property_data["id"]],
            "warnings": warnings, "status": "complete"}
