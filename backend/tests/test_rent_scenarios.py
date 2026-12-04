"""Regression tests: isolated synthetic rent comparisons, no DB mutation or model use."""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
import json

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, func
from sqlalchemy.orm import sessionmaker
import pytest

from app.main import app
from app.db.base import Base
from app.db.session import get_session
from app.db.seed import seed_demo
from app.models.records import RentalComparable, AnalysisRun, AgentExecution
from app.schemas.finance import FinancialInputs
from app.services.calculator import calculate_financials
from app.services.rent_scenarios import compare_rent_scenarios

ROOT = Path(__file__).resolve().parents[2]
DATA = json.loads((ROOT / "data/synthetic/property_dallas_demo.json").read_text(encoding="utf8"))
COMPS = json.loads((ROOT / "data/synthetic/rental_comparables.json").read_text(encoding="utf8"))


@pytest.fixture
def scenario_client(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'scenarios.sqlite'}")

    @event.listens_for(engine, "connect")
    def fk_on(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        seed_demo(session)

    def db_override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = db_override
    try:
        with TestClient(app) as client:
            yield client, factory
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_scenarios_share_same_financial_tool_and_immutable_inputs():
    case = deepcopy(DATA)
    params = FinancialInputs.model_validate({**case["financial_inputs"], "monthly_rent": 3500})
    result = compare_rent_scenarios(case, COMPS, params)
    assert result["status"] == "complete"
    assert result["comparable_count"] == 4
    assert set(result["comparable_ids"]) == {"COMP-001", "COMP-002", "COMP-003", "COMP-004"}
    assert result["analyst"]["monthly_rent"] == 3500
    assert result["comparable_median"]["monthly_rent"] == 2400
    assert result["analyst"]["financial_metrics"] == calculate_financials(params).model_dump(mode="json")
    median_inputs = params.model_copy(update={"monthly_rent": Decimal("2400")})
    assert result["comparable_median"]["financial_metrics"] == calculate_financials(median_inputs).model_dump(mode="json")
    assert result["analyst"]["financial_metrics"]["annual_cash_flow"] == 5328.37
    assert result["comparable_median"]["financial_metrics"]["annual_cash_flow"] == -6208.43
    assert result["delta"]["annual_cash_flow"] == 11536.80
    assert "UNSUPPORTED_RENT_PREMIUM" in [r["code"] for r in result["analyst"]["risk_findings"]]
    assert "UNSUPPORTED_RENT_PREMIUM" not in [r["code"] for r in result["comparable_median"]["risk_findings"]]
    assert params.monthly_rent == Decimal("3500")
    assert case == DATA  # original evidence remains untouched
    assert COMPS == json.loads((ROOT / "data/synthetic/rental_comparables.json").read_text(encoding="utf8"))


def test_missing_market_evidence_never_invents_median():
    params = FinancialInputs.model_validate(DATA["financial_inputs"])
    result = compare_rent_scenarios(DATA, COMPS[:2], params)
    assert result["status"] == "insufficient_evidence"
    assert result["comparable_median"] is None
    assert result["delta"] is None
    assert result["analyst"]["deal_score"] is None
    result2 = compare_rent_scenarios(DATA, [{**item, "location": "Austin, TX, USA"} for item in COMPS], params)
    assert result2["status"] == "insufficient_evidence"
    assert result2["comparable_ids"] == []


def test_scenario_endpoint_is_read_only_and_fully_validated(scenario_client):
    client, factory = scenario_client
    request = {**DATA["financial_inputs"], "monthly_rent": 3500}
    with factory() as db:
        original = (db.scalar(select(func.count()).select_from(AnalysisRun)),
                    db.scalar(select(func.count()).select_from(AgentExecution)))
    response = client.post("/api/v1/properties/DFW-001/rent-scenarios", json=request)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["analyst"]["monthly_rent"] == 3500
    assert data["comparable_median"]["monthly_rent"] == 2400
    assert data["delta"]["annual_cash_flow"] == 11536.8
    assert "synthetic" in data["source_notice"].lower()
    with factory() as db:
        current = (db.scalar(select(func.count()).select_from(AnalysisRun)),
                   db.scalar(select(func.count()).select_from(AgentExecution)))
    assert original == current == (0, 0)
    assert client.post("/api/v1/properties/NO-PROP/rent-scenarios", json=request).status_code == 404
    assert client.post("/api/v1/properties/DFW-001/rent-scenarios", json={**request, "monthly_rent": -1}).status_code == 422
    assert client.post("/api/v1/properties/DFW-001/rent-scenarios", json={**request, "not_allowed": 4}).status_code == 422
    with factory() as db:
        comps = db.scalars(select(RentalComparable).where(RentalComparable.property_id == "DFW-001")).all()
        for comp in comps[2:]:
            db.delete(comp)
        db.commit()
    no_evidence = client.post("/api/v1/properties/DFW-001/rent-scenarios", json=request)
    assert no_evidence.status_code == 200
    assert no_evidence.json()["status"] == "insufficient_evidence"
    assert no_evidence.json()["comparable_median"] is None
