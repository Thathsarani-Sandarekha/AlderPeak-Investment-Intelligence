"""Financial tool invokes the authoritative deterministic calculator."""
from app.schemas.finance import FinancialInputs
from app.services.calculator import calculate_financials


def run_financial_tool(inputs: FinancialInputs) -> dict:
    return {"status": "complete", "tool_name": "calculate_financials",
            "calculator_version": "finance-v1",
            "metrics": calculate_financials(inputs).model_dump(mode="json")}
