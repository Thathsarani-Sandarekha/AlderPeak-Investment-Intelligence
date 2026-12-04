"""Runs against real PostgreSQL only when RUN_POSTGRES_TESTS=1 (CI service)."""
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import get_engine
from app.main import app

pytestmark = pytest.mark.skipif(os.getenv("RUN_POSTGRES_TESTS") != "1", reason="PostgreSQL integration test requires explicit opt-in")


def test_real_postgres_migration_seed_and_save():
    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0003_reviews"
        assert conn.execute(text("SELECT COUNT(*) FROM rental_comparables")).scalar() >= 4
    with TestClient(app) as client:
        listing = client.get("/api/v1/properties/DFW-001")
        assert listing.status_code == 200
        assert listing.json()["source_type"] == "synthetic"
        record = client.post("/api/v1/properties/DFW-001/analyses", json={
            "financial_inputs": {"purchase_price": 320000, "monthly_rent": 2400,
                                  "annual_property_tax": 6400, "annual_insurance": 2100}
        })
        assert record.status_code == 201, record.text
        assert client.get(f"/api/v1/analyses/{record.json()['id']}").json()["financial_metrics"] == record.json()["financial_metrics"]
        agent = client.post("/api/v1/properties/DFW-001/agent-analyses", json={
            "financial_inputs": {"purchase_price": 320000, "monthly_rent": 3500}, "use_llm": False})
        assert agent.status_code == 201, agent.text
        run = agent.json()
        assert len(run["events"]) == 6
        assert client.get(f"/api/v1/agent-analyses/{run['id']}/report.pdf").content.startswith(b"%PDF-")
