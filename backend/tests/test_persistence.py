from decimal import Decimal
"""API contract tests use SQLite to avoid needing PostgreSQL for every test run."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app as fastapi_app
from app.db.base import Base
from app.db.session import get_session
from app.db.seed import seed_demo
import app.models  # noqa: F401


@pytest.fixture
def db_client():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def fk_on(dbapi_conn, connection_record):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    def override_db():
        with factory() as db:
            yield db
    fastapi_app.dependency_overrides[get_session] = override_db
    try:
        with TestClient(fastapi_app) as client:
            yield client, factory
    finally:
        fastapi_app.dependency_overrides.clear()
        engine.dispose()


def test_seed_idempotency_and_read_evidence(db_client):
    client, factory = db_client
    with factory() as session:
        assert seed_demo(session) == {"new_properties": 1, "new_comparables": 4}
        assert seed_demo(session) == {"new_properties": 0, "new_comparables": 0}
    records = client.get("/api/v1/properties")
    assert records.status_code == 200
    assert len(records.json()) == 1
    assert records.json()[0]["source_type"] == "synthetic"
    assert records.json()[0]["asking_price"] == "320000.00"
    comps = client.get("/api/v1/properties/DFW-001/comparables")
    assert comps.status_code == 200
    assert len(comps.json()) == 4
    assert all(c["source_type"] == "synthetic" for c in comps.json())
    assert all(c["source_date"] is None for c in comps.json())  # don't invent source dates


def test_property_creation_validation_duplicate_and_not_found(db_client):
    client, factory = db_client
    payload = {
        "title": "Synthetic Plano rental", "city": "Plano", "state": "TX", "bedrooms": 3,
        "bathrooms": 2, "interior_sqft": 1500, "asking_price": "310000",
        "source_type": "synthetic", "source_label": "Test fixture created for evaluation"
    }
    created = client.post("/api/v1/properties", json={**payload, "id": "DFW-TEST"})
    assert created.status_code == 201
    assert client.get("/api/v1/properties/DFW-TEST").status_code == 200
    assert client.post("/api/v1/properties", json={**payload, "id": "DFW-TEST"}).status_code == 409
    assert client.post("/api/v1/properties", json={**payload, "asking_price": -10}).status_code == 422
    assert client.post("/api/v1/properties", json={**payload, "source_type": "verified_mls"}).status_code == 422
    assert client.get("/api/v1/properties/not-found").status_code == 404


def test_comparable_creation_and_scope(db_client):
    client, factory = db_client
    with factory() as db:
        seed_demo(db)
    data = {"id": "COMP-NEW", "location": "Dallas TX", "bedrooms": 3, "bathrooms": 2,
            "interior_sqft": 1700, "monthly_rent": "2500.00", "source_type": "synthetic", "source_label": "Synthetic comparison"}
    created = client.post("/api/v1/properties/DFW-001/comparables", json=data)
    assert created.status_code == 201
    assert created.json()["property_id"] == "DFW-001"
    assert client.post("/api/v1/properties/DFW-001/comparables", json=data).status_code == 409
    assert client.post("/api/v1/properties/MISSING/comparables", json=data).status_code == 404
    assert client.post("/api/v1/properties/DFW-001/comparables", json={**data, "monthly_rent": -100}).status_code == 422
    assert len(client.get("/api/v1/properties/DFW-001/comparables").json()) == 5


def test_analyses_are_immutable_versioned_snapshots(db_client):
    client, factory = db_client
    with factory() as db:
        seed_demo(db)
    initial = {"purchase_price": 320000, "monthly_rent": 2400, "vacancy_pct": 5,
               "annual_property_tax": 6400, "annual_insurance": 2100,
               "annual_maintenance": 2400, "property_management_pct": 8,
               "annual_capex_reserve": 1800, "down_payment_pct": 25,
               "annual_interest_rate_pct": 6.75, "closing_costs": 9000,
               "upfront_renovation": 5000}
    first = client.post("/api/v1/properties/DFW-001/analyses", json={"financial_inputs": initial})
    assert first.status_code == 201, first.text
    assert first.json()["financial_metrics"]["net_operating_income"] == 14271.2
    assert first.json()["status"] == "financial_snapshot"
    assert Decimal(first.json()["financial_inputs"]["purchase_price"]) == Decimal("320000")
    assert first.json()["input_warnings"] == []
    second = client.post("/api/v1/properties/DFW-001/analyses", json={"financial_inputs": {**initial, "monthly_rent": 2600}})
    assert second.status_code == 201
    assert second.json()["id"] != first.json()["id"]
    assert "RENT_ASSUMPTION_DIFFERS_FROM_LISTING" in second.json()["input_warnings"]
    loaded = client.get(f"/api/v1/analyses/{first.json()['id']}")
    assert loaded.status_code == 200
    assert Decimal(loaded.json()["financial_inputs"]["monthly_rent"]) == Decimal("2400")
    assert loaded.json()["financial_metrics"] == first.json()["financial_metrics"]
    history = client.get("/api/v1/properties/DFW-001/analyses")
    assert len(history.json()) == 2
    assert all("cash_on_cash_pct" not in row for row in history.json())  # compact summaries
    assert client.get("/api/v1/analyses/not-a-run").status_code == 404
    assert client.post("/api/v1/properties/MISSING/analyses", json={"financial_inputs": initial}).status_code == 404


def test_analyses_validate_before_storage(db_client):
    client, factory = db_client
    with factory() as db:
        seed_demo(db)
    bad = {"financial_inputs": {"purchase_price": 320000, "monthly_rent": 2400, "annual_interest_rate_pct": "NaN"}}
    assert client.post("/api/v1/properties/DFW-001/analyses", json=bad).status_code == 422
    assert client.get("/api/v1/properties/DFW-001/analyses").json() == []
