"""Human review contracts. Local demo: reviewer names are not authenticated identities."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated

ReviewDecision = Literal["approved", "rejected", "revision_requested"]
ReviewerName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
ReviewerNotes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class ReviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: ReviewDecision
    reviewer: ReviewerName
    notes: ReviewerNotes = ""


class ReviewRead(BaseModel):
    id: str
    execution_id: str
    version: int
    decision: ReviewDecision
    reviewer: str
    notes: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ReportHistoryRead(BaseModel):
    execution_id: str
    property_id: str
    analysis_id: str
    created_at: datetime
    completed_at: datetime | None
    status: str
    review_status: str
    report_score: float | None
    execution_mode: str
    report_version: int = 1
