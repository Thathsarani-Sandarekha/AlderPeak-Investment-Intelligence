"""Idempotent seed command. Only synthetic records; never overwrite existing user data."""
import json
from pathlib import Path
from datetime import date

from sqlalchemy import select

from app.db.session import get_engine
from app.models.records import PropertyRecord, RentalComparable
from sqlalchemy.orm import Session

DATA_PATH = Path(__file__).resolve().parents[3] / "data" / "synthetic"


def seed_demo(session: Session) -> dict:
    listing = json.loads((DATA_PATH / "property_dallas_demo.json").read_text(encoding="utf-8"))
    comps = json.loads((DATA_PATH / "rental_comparables.json").read_text(encoding="utf-8"))
    created_property = 0
    created_comps = 0
    if session.get(PropertyRecord, listing["id"]) is None:
        session.add(PropertyRecord(
            id=listing["id"], title="Dallas single-family rental",
            city=listing["city"], state=listing["state"], country=listing["country"],
            property_type=listing["property_type"], bedrooms=listing["bedrooms"],
            bathrooms=listing["bathrooms"], interior_sqft=listing["interior_sqft"],
            asking_price=listing["asking_price"], estimated_monthly_rent=listing["estimated_monthly_rent"],
            source_type="synthetic", source_label=listing["source_label"],
            source_date=date.fromisoformat(listing["source_date"]),
        ))
        created_property = 1
    session.flush()
    for comp in comps:
        if session.get(RentalComparable, comp["id"]) is None:
            session.add(RentalComparable(
                id=comp["id"], property_id=listing["id"], location=comp["location"],
                bedrooms=comp["bedrooms"], bathrooms=comp["bathrooms"],
                interior_sqft=comp["interior_sqft"], monthly_rent=comp["monthly_rent"],
                source_type="synthetic", source_label=comp["source_label"],
            ))
            created_comps += 1
    session.commit()
    return {"new_properties": created_property, "new_comparables": created_comps}


if __name__ == "__main__":
    with Session(get_engine()) as db:
        print(json.dumps(seed_demo(db)))
