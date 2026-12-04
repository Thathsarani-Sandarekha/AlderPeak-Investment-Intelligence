"""Property and financial analysis persistence endpoints."""
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.models.records import PropertyRecord, RentalComparable, AnalysisRun
from app.schemas.property import PropertyCreate, PropertyRead, ComparableCreate, ComparableRead
from app.schemas.analysis import AnalysisCreate, AnalysisRead, AnalysisSummary
from app.services.calculator import calculate_financials

router = APIRouter(prefix="/api/v1", tags=["property-records"])


def require_property(db: Session, property_id: str) -> PropertyRecord:
    property_record = db.get(PropertyRecord, property_id)
    if property_record is None:
        raise HTTPException(status_code=404, detail="Property not found")
    return property_record


def as_analysis(record: AnalysisRun) -> AnalysisRead:
    return AnalysisRead(
        id=record.id, property_id=record.property_id, status=record.status,
        calculator_version=record.calculator_version, property_snapshot=record.property_snapshot,
        financial_inputs=record.input_snapshot, financial_metrics=record.financial_snapshot,
        input_warnings=record.input_warnings, created_at=record.created_at,
    )


@router.get("/properties", response_model=list[PropertyRead])
def list_properties(db: Session = Depends(get_session)):
    return db.scalars(select(PropertyRecord).order_by(PropertyRecord.created_at.desc(), PropertyRecord.id)).all()


@router.post("/properties", response_model=PropertyRead, status_code=status.HTTP_201_CREATED)
def create_property(payload: PropertyCreate, db: Session = Depends(get_session)):
    data = payload.model_dump(exclude={"id"})
    record = PropertyRecord(id=payload.id or f"PROP-{uuid4().hex[:12].upper()}", **data)
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Property ID already exists") from None
    db.refresh(record)
    return record


@router.get("/properties/{property_id}", response_model=PropertyRead)
def get_property(property_id: str, db: Session = Depends(get_session)):
    return require_property(db, property_id)


@router.get("/properties/{property_id}/comparables", response_model=list[ComparableRead])
def list_comps(property_id: str, db: Session = Depends(get_session)):
    require_property(db, property_id)
    return db.scalars(select(RentalComparable).where(RentalComparable.property_id == property_id).order_by(RentalComparable.id)).all()


@router.post("/properties/{property_id}/comparables", response_model=ComparableRead, status_code=201)
def create_comp(property_id: str, payload: ComparableCreate, db: Session = Depends(get_session)):
    require_property(db, property_id)
    record = RentalComparable(
        id=payload.id or f"COMP-{uuid4().hex[:12].upper()}",
        property_id=property_id, **payload.model_dump(exclude={"id"}),
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Comparable ID already exists") from None
    db.refresh(record)
    return record


@router.post("/properties/{property_id}/analyses", response_model=AnalysisRead, status_code=201)
def save_analysis(property_id: str, payload: AnalysisCreate, db: Session = Depends(get_session)):
    prop = require_property(db, property_id)
    metrics = calculate_financials(payload.financial_inputs)
    warnings = []
    if abs(payload.financial_inputs.purchase_price - prop.asking_price) > 0:
        warnings.append("UNDERWRITING_PRICE_DIFFERS_FROM_LISTING")
    if prop.estimated_monthly_rent is not None and payload.financial_inputs.monthly_rent != prop.estimated_monthly_rent:
        warnings.append("RENT_ASSUMPTION_DIFFERS_FROM_LISTING")
    record = AnalysisRun(
        id=str(uuid4()), property_id=property_id,
        status="financial_snapshot", calculator_version="finance-v1",
        property_snapshot=PropertyRead.model_validate(prop).model_dump(mode="json"),
        input_snapshot=payload.financial_inputs.model_dump(mode="json"),
        financial_snapshot=metrics.model_dump(mode="json"), input_warnings=warnings,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return as_analysis(record)


@router.get("/properties/{property_id}/analyses", response_model=list[AnalysisSummary])
def list_analyses(property_id: str, db: Session = Depends(get_session)):
    require_property(db, property_id)
    runs = db.scalars(select(AnalysisRun).where(AnalysisRun.property_id == property_id).order_by(AnalysisRun.created_at.desc(), AnalysisRun.id.desc()).limit(50)).all()
    return [AnalysisSummary(id=r.id, property_id=r.property_id, status=r.status, created_at=r.created_at,
                            annual_cash_flow=r.financial_snapshot["annual_cash_flow"],
                            cap_rate_pct=r.financial_snapshot["cap_rate_pct"],
                            warning_codes=r.financial_snapshot["warning_codes"]) for r in runs]


@router.get("/analyses/{run_id}", response_model=AnalysisRead)
def get_analysis(run_id: str, db: Session = Depends(get_session)):
    record = db.get(AnalysisRun, run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return as_analysis(record)
