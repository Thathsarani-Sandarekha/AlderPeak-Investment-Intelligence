"""Append-only local-demo report review and deterministic PDF export endpoints.

No user authentication is present. This is NOT a production authorization system.
Reviewing a screening report is NOT approving a property acquisition.
"""
from datetime import timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.persistence import require_property
from app.db.session import get_session
from app.models.records import AgentExecution, AnalysisRun, InvestmentReview
from app.schemas.reviews import ReviewCreate, ReviewRead, ReportHistoryRead
from app.services.pdf_reports import create_investment_pdf
from app.cloud.s3_storage import ArchiveDisabled, S3Archive
from app.observability.logging_config import log_event

router = APIRouter(prefix="/api/v1", tags=["human-review-and-reports"])


def require_run(db: Session, execution_id: str) -> AgentExecution:
    run = db.get(AgentExecution, execution_id)
    if not run:
        raise HTTPException(status_code=404, detail="Agent execution not found")
    return run


def latest_review(db: Session, execution_id: str) -> InvestmentReview | None:
    return db.scalars(select(InvestmentReview)
        .where(InvestmentReview.execution_id == execution_id)
        .order_by(InvestmentReview.version.desc()).limit(1)).first()


@router.get("/agent-analyses/{execution_id}/reviews", response_model=list[ReviewRead])
def list_reviews(execution_id: str, db: Session = Depends(get_session)):
    require_run(db, execution_id)
    return db.scalars(select(InvestmentReview)
        .where(InvestmentReview.execution_id == execution_id)
        .order_by(InvestmentReview.version)).all()


@router.post("/agent-analyses/{execution_id}/reviews", response_model=ReviewRead, status_code=201)
def submit_review(execution_id: str, payload: ReviewCreate, db: Session = Depends(get_session)):
    # Lock the execution parent to serialize decisions, supported by PostgreSQL.
    run = db.scalars(select(AgentExecution).where(AgentExecution.id == execution_id).with_for_update()).first()
    if not run:
        raise HTTPException(status_code=404, detail="Agent execution not found")
    if run.status != "completed" or not run.report_snapshot:
        raise HTTPException(status_code=409, detail="Only completed reports can be reviewed")
    if latest_review(db, execution_id):
        raise HTTPException(status_code=409, detail="Report already reviewed. Submit a new analysis for revised assumptions")
    if payload.decision in {"rejected", "revision_requested"} and not payload.notes:
        raise HTTPException(status_code=422, detail="Reviewer notes are required for rejection or revision")
    evidence_review = (run.report_snapshot or {}).get("due_diligence") or {}
    if (payload.decision == "approved" and evidence_review.get("human_escalation_required")
            and len(payload.notes.strip()) < 20):
        raise HTTPException(status_code=422,
                            detail="A rationale of at least 20 characters is required to approve an unresolved conflict")
    # A reviewer may attest to accepting a screening report; this is never a purchase authorization.
    review = InvestmentReview(id=str(uuid4()), execution_id=execution_id, version=1,
                              decision=payload.decision, reviewer=payload.reviewer, notes=payload.notes)
    db.add(review)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Review already recorded") from None
    db.refresh(review)
    return review


@router.get("/properties/{property_id}/reports", response_model=list[ReportHistoryRead])
def report_history(property_id: str, db: Session = Depends(get_session)):
    require_property(db, property_id)
    runs = db.scalars(select(AgentExecution)
        .join(AnalysisRun, AgentExecution.analysis_id == AnalysisRun.id)
        .where(AnalysisRun.property_id == property_id)
        .order_by(AgentExecution.created_at.desc(), AgentExecution.id.desc())
        .limit(30)).all()
    history = []
    for run in runs:
        score = (run.report_snapshot or {}).get("score") or {}
        review = latest_review(db, run.id)
        history.append(ReportHistoryRead(
            execution_id=run.id, property_id=property_id, analysis_id=run.analysis_id,
            created_at=run.created_at, completed_at=run.completed_at,
            status=run.status, review_status=review.decision if review else "pending_human_review",
            report_score=score.get("score"), execution_mode=run.execution_mode))
    return history


def render_saved_report(execution_id: str, db: Session):
    run = require_run(db, execution_id)
    if run.status != "completed" or not run.report_snapshot:
        raise HTTPException(status_code=409, detail="No completed report is available for PDF export")
    analysis = db.get(AnalysisRun, run.analysis_id)
    if analysis is None:
        raise HTTPException(status_code=409, detail="Report analysis snapshot is unavailable")
    review = latest_review(db, execution_id)
    review_data = None
    if review:
        stamp = review.created_at
        if stamp is not None and stamp.tzinfo is not None:
            stamp = stamp.astimezone(timezone.utc)
        review_data = {
            "decision": review.decision, "reviewer": review.reviewer,
            "notes": review.notes, "version": review.version,
            "created_at": stamp.isoformat() if stamp else None,
        }
    document = create_investment_pdf(
        execution_id=run.id, analysis_id=analysis.id, report=run.report_snapshot,
        property_snapshot=analysis.property_snapshot, financial_inputs=analysis.input_snapshot,
        financial_metrics=analysis.financial_snapshot,
        review=review_data, created_at=run.created_at)
    return document, analysis, run, review


@router.get("/agent-analyses/{execution_id}/report.pdf")
def export_report_pdf(execution_id: str, db: Session = Depends(get_session)):
    document, analysis, _, _ = render_saved_report(execution_id, db)
    return Response(content=document, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="AlderPeak-{analysis.property_id}-{execution_id[:8]}.pdf"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    })


@router.post("/agent-analyses/{execution_id}/archive", status_code=201)
def archive_report(execution_id: str, db: Session = Depends(get_session)):
    """Explicit optional archive action. Local export never requires cloud credentials."""
    document, analysis, run, review = render_saved_report(execution_id, db)
    # The portfolio integration is deliberately restricted to labeled synthetic data.
    evidence = run.report_snapshot.get("evidence_snapshot")
    if (not evidence or evidence.get("property", {}).get("source_type") != "synthetic"
            or any(c.get("source_type") != "synthetic" for c in evidence.get("comparables", []))):
        raise HTTPException(status_code=409, detail="Cloud archive supports synthetic evidence only")
    # Explicit operator action: reviewed PDFs include reviewer name and notes.
    # Use fictional reviewer details only; never expose this unauthenticated endpoint publicly.
    version = review.version if review else 0
    try:
        archive = S3Archive.from_env()
        keys = archive.archive(run.id, version, document, evidence)
    except ArchiveDisabled:
        raise HTTPException(status_code=409, detail="S3 archive disabled. Local PDF download remains available") from None
    except Exception as exc:
        log_event("archive_failed", run_id=run.id, error_code=type(exc).__name__, review_version=version)
        raise HTTPException(status_code=503, detail="S3 archive unavailable. Local PDF download remains available") from None
    log_event("archive_completed", run_id=run.id, review_version=version)
    return {"execution_id": run.id, "review_version": version, **keys}
