"""Local demonstration endpoints. No authentication; NEVER expose to public traffic."""
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.persistence import require_property
from app.db.session import get_session
from app.models.records import AgentEvent, AgentExecution, AnalysisRun, RentalComparable, InvestmentReview
from app.schemas.agents import AgentRunRead, AgentRunRequest, AgentEventRead
from app.schemas.property import PropertyRead, ComparableRead
from app.services.calculator import calculate_financials
from app.observability.logging_config import log_event

router = APIRouter(prefix="/api/v1", tags=["investment-analyst"])


def as_agent_run(execution: AgentExecution, db: Session) -> AgentRunRead:
    events = db.scalars(select(AgentEvent)
                        .where(AgentEvent.execution_id == execution.id)
                        .order_by(AgentEvent.sequence)).all()
    last_review = db.scalars(select(InvestmentReview)
                             .where(InvestmentReview.execution_id == execution.id)
                             .order_by(InvestmentReview.version.desc()).limit(1)).first()
    return AgentRunRead(
        review_status=last_review.decision if last_review else "pending_human_review",
        id=execution.id, analysis_id=execution.analysis_id, status=execution.status,
        execution_mode=execution.execution_mode, total_tokens=execution.total_tokens,
        report=execution.report_snapshot,
        events=[AgentEventRead(sequence=e.sequence, agent=e.agent, action=e.action,
                               elapsed_ms=float(e.elapsed_ms), details=e.details,
                               llm_used=e.llm_used, tokens=e.tokens, model_error=e.model_error)
                for e in events],
        created_at=execution.created_at, completed_at=execution.completed_at,
        error_code=execution.error_code,
    )


@router.post("/properties/{property_id}/agent-analyses", response_model=AgentRunRead, status_code=201)
def execute_agent_analysis(property_id: str, payload: AgentRunRequest, db: Session = Depends(get_session)):
    prop = require_property(db, property_id)
    comps = db.scalars(select(RentalComparable)
                       .where(RentalComparable.property_id == property_id)
                       .order_by(RentalComparable.id)).all()
    property_data = PropertyRead.model_validate(prop).model_dump(mode="json")
    comparable_data = [ComparableRead.model_validate(c).model_dump(mode="json") for c in comps]
    input_data = payload.financial_inputs.model_dump(mode="json")
    # Each agent execution preserves the exact assumptions and base calculator results.
    snapshot = AnalysisRun(
        id=str(uuid4()), property_id=property_id, status="financial_snapshot",
        calculator_version="finance-v1", property_snapshot=property_data,
        input_snapshot=input_data,
        financial_snapshot=calculate_financials(payload.financial_inputs).model_dump(mode="json"),
        input_warnings=[],
    )
    run = AgentExecution(id=str(uuid4()), analysis_id=snapshot.id,
                         status="running", execution_mode="pending", total_tokens=0)
    db.add(snapshot)
    # The execution refers to this analysis via analysis_id. Without an ORM
    # relationship, SQLAlchemy may otherwise INSERT the child record first.
    # Flush the parent in this transaction before writing the child.
    db.flush()
    db.add(run)
    db.commit()
    db.refresh(run)
    log_event("analysis_started", run_id=run.id)
    try:
        from app.graph.workflow import run_workflow
        # API remains compatible with earlier frontend requests.
        if payload.due_diligence:
            result = run_workflow(property_data, comparable_data, input_data, use_llm=payload.use_llm,
                                  due_diligence=True,
                                  evidence_claims=[c.model_dump(mode="json") for c in payload.evidence_claims])
        else:
            result = run_workflow(property_data, comparable_data, input_data, use_llm=payload.use_llm)
        for i, event in enumerate(result["events"], 1):
            db.add(AgentEvent(
                execution_id=run.id, sequence=i, agent=event["agent"], action=event["action"],
                elapsed_ms=event["elapsed_ms"], details=event["details"],
                llm_used=event["llm_used"], tokens=event["tokens"],
                model_error=event["model_error"],
            ))
        run.status = "completed"
        run.execution_mode = result["execution_mode"]
        run.total_tokens = result["total_tokens"]
        # Freeze source facts with this run; never fetch future mutable market data for its PDF.
        result["report"]["evidence_snapshot"] = {
            "property": property_data,
            "comparables": comparable_data,
            "evidence_claims": [c.model_dump(mode="json") for c in payload.evidence_claims] if payload.due_diligence else [],
        }
        run.report_snapshot = result["report"]
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)
        for event in result["events"]:
            log_event("agent_step", run_id=run.id, **{k: event[k] for k in
                ("agent", "action", "elapsed_ms", "tokens", "llm_used", "model_error")})
        log_event("analysis_completed", run_id=run.id, execution_mode=run.execution_mode, tokens=run.total_tokens)
        return as_agent_run(run, db)
    except Exception as exc:
        db.rollback()
        run.status = "failed"
        run.error_code = type(exc).__name__[:80]  # do not leak secrets or stack traces
        run.execution_mode = "failed"
        run.completed_at = datetime.now(timezone.utc)
        db.add(run)
        db.commit()
        log_event("analysis_failed", run_id=run.id, error_code=run.error_code)
        raise HTTPException(status_code=503,
                            detail="Investment analysis unavailable. Check server logs and configuration.") from None


@router.get("/agent-analyses/{execution_id}", response_model=AgentRunRead)
def get_agent_analysis(execution_id: str, db: Session = Depends(get_session)):
    run = db.get(AgentExecution, execution_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Agent execution not found")
    return as_agent_run(run, db)


@router.get("/properties/{property_id}/agent-analyses", response_model=list[AgentRunRead])
def list_agent_analyses(property_id: str, db: Session = Depends(get_session)):
    require_property(db, property_id)
    runs = db.scalars(select(AgentExecution).join(AnalysisRun,
                         AgentExecution.analysis_id == AnalysisRun.id)
                      .where(AnalysisRun.property_id == property_id)
                      .order_by(AgentExecution.created_at.desc(), AgentExecution.id.desc())
                      .limit(20)).all()
    return [as_agent_run(run, db) for run in runs]
