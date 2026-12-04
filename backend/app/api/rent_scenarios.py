"""Read-only local-demo endpoint to compare underwriting rent assumptions."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.persistence import require_property
from app.db.session import get_session
from app.models.records import RentalComparable
from app.schemas.finance import FinancialInputs
from app.schemas.rent_scenarios import RentScenarioComparisonRead
from app.schemas.property import ComparableRead, PropertyRead
from app.services.rent_scenarios import compare_rent_scenarios

router = APIRouter(prefix="/api/v1", tags=["rent-scenario-comparison"])


@router.post("/properties/{property_id}/rent-scenarios", response_model=RentScenarioComparisonRead)
def compare_property_rents(property_id: str, payload: FinancialInputs,
                           db: Session = Depends(get_session)):
    prop = require_property(db, property_id)
    comps = db.scalars(select(RentalComparable)
                       .where(RentalComparable.property_id == property_id)
                       .order_by(RentalComparable.id)).all()
    return compare_rent_scenarios(
        PropertyRead.model_validate(prop).model_dump(mode="json"),
        [ComparableRead.model_validate(c).model_dump(mode="json") for c in comps],
        payload,
    )
