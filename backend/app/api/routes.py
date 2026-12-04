"""Stateless preview endpoints retained for backward compatibility."""
import json
from pathlib import Path
from fastapi import APIRouter

from app.schemas.finance import FinancialInputs, FinancialMetrics
from app.services.calculator import calculate_financials

router = APIRouter(prefix="/api/v1", tags=["screening-preview"])
PROJECT_ROOT = Path(__file__).resolve().parents[3]

@router.get("/health")
def health():
    return {"status": "ok", "architecture": "single_llm_with_deterministic_tools", "mode": "investment_screening"}

@router.get("/demo-case")
def demo_case():
    property_record = json.loads((PROJECT_ROOT / "data/synthetic/property_dallas_demo.json").read_text(encoding="utf-8"))
    comparable_records = json.loads((PROJECT_ROOT / "data/synthetic/rental_comparables.json").read_text(encoding="utf-8"))
    return {"property": property_record, "comparables": comparable_records,
            "data_notice": "Entirely synthetic demonstration data; not actual Dallas market evidence."}

@router.post("/financials/preview", response_model=FinancialMetrics)
def financial_preview(inputs: FinancialInputs):
    return calculate_financials(inputs)
