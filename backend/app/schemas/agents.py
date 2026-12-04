"""API contract for a traceable, draft-only investment analysis execution."""
from datetime import datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.finance import FinancialInputs


class EvidenceClaim(BaseModel):
    """Manually entered, unverified evidence for synthetic due diligence scenarios."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    source_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
    kind: Literal["lease_monthly_rent", "inspection_repair_cost"]
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    source_label: str = Field(default="User-entered synthetic claim", min_length=1, max_length=120)


class AgentRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    financial_inputs: FinancialInputs
    use_llm: bool = True
    due_diligence: bool = False
    evidence_claims: list[EvidenceClaim] = Field(default_factory=list, max_length=10)


class AgentEventRead(BaseModel):
    sequence: int
    agent: str
    action: str
    elapsed_ms: float
    details: dict
    llm_used: bool
    tokens: int
    model_error: str | None


class AgentRunRead(BaseModel):
    id: str
    analysis_id: str
    status: Literal["running", "completed", "failed"]
    execution_mode: str
    total_tokens: int
    report: dict | None
    events: list[AgentEventRead]
    created_at: datetime
    completed_at: datetime | None
    error_code: str | None
    review_status: str = "pending_human_review"
