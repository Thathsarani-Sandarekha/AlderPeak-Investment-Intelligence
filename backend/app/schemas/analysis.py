"""One immutable financial assessment per analysis run."""
from datetime import datetime
from pydantic import BaseModel, ConfigDict

from app.schemas.finance import FinancialInputs, FinancialMetrics


class AnalysisCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    financial_inputs: FinancialInputs


class AnalysisRead(BaseModel):
    id: str
    property_id: str
    status: str
    calculator_version: str
    property_snapshot: dict
    financial_inputs: FinancialInputs
    financial_metrics: FinancialMetrics
    input_warnings: list[str]
    created_at: datetime


class AnalysisSummary(BaseModel):
    id: str
    property_id: str
    status: str
    created_at: datetime
    annual_cash_flow: float
    cap_rate_pct: float
    warning_codes: list[str]
