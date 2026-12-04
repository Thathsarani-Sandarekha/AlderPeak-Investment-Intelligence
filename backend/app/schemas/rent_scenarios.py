"""Typed outputs for a read-only rent-assumption sensitivity comparison."""
from typing import Literal
from pydantic import BaseModel, ConfigDict

from app.schemas.finance import FinancialMetrics


class RiskFindingRead(BaseModel):
    code: str
    severity: str
    message: str
    evidence_ids: list[str]


class ScenarioRead(BaseModel):
    label: str
    monthly_rent: float
    financial_metrics: FinancialMetrics
    deal_score: float | None
    score_status: str
    risk_findings: list[RiskFindingRead]
    downside_cash_flow: float


class ScenarioDelta(BaseModel):
    monthly_rent: float
    annual_cash_flow: float
    deal_score: float | None


class RentScenarioComparisonRead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["complete", "insufficient_evidence"]
    reference_type: Literal["synthetic_or_user_provided_comparable_median"]
    source_notice: str
    comparable_ids: list[str]
    comparable_count: int
    analyst: ScenarioRead
    comparable_median: ScenarioRead | None
    delta: ScenarioDelta | None
    reason: str | None
