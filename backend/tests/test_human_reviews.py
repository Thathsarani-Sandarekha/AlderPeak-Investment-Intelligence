"""Human review contract tests with SQLite foreign keys and offline model mode."""
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.agents import execute_agent_analysis
from app.db.base import Base
from app.db.seed import seed_demo
from app.db.session import get_session
from app.graph import workflow
from app.main import app
from app.models.records import AnalysisRun, AgentExecution, InvestmentReview


@pytest.fixture
def seeded_client(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    @event.listens_for(engine, "connect")
    def foreign_keys(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        seed_demo(session)

    def fake_run(prop, comps, inputs, *, use_llm):
        return {
            "execution_mode": "rules_only", "total_tokens": 0,
            "report": {
                "status": "draft_pending_human_review", "summary": "Synthetic Dallas deal needs further verification.",
                "recommendation": "requires_further_review", "property_id": "DFW-001",
                "market": {"comparable_count": 4, "rent_min": 2250, "rent_median": 2400,
                           "rent_max": 2550, "rent_premium_pct": 45.83, "comparable_ids": ["COMP-001", "COMP-002"],
                           "warnings": ["RENT_ABOVE_COMPARABLE_RANGE"]},
                "risk": {"findings": [{"code": "UNSUPPORTED_RENT_PREMIUM", "severity": "high",
                                        "message": "Assumed rent is above synthetic comparables."}],
                         "downside_scenario": {"monthly_rent": 2500, "vacancy_pct": 10, "annual_cash_flow": -81}},
                "score": {"score": 49.3, "weights": {"market_support": 20},
                          "subscores": {"market_support": 40}},
                "evidence_ids": ["DFW-001", "COMP-001"],
                "limitations": ["Synthetic observations are not verified appraisals."]
            },
            "events": [{"agent": "InvestmentAnalyst", "action": "delegated", "elapsed_ms": 1.0,
                        "details": {"tasks": ["property", "market"]}, "llm_used": False,
                        "tokens": 0, "model_error": None}],
        }
    monkeypatch.setattr(workflow, "run_workflow", fake_run)

    def db_override():
        with factory() as db:
            yield db

    app.dependency_overrides[get_session] = db_override
    try:
        with TestClient(app) as client:
            yield client, factory
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def new_run(client):
    resp = client.post("/api/v1/properties/DFW-001/agent-analyses", json={
        "financial_inputs": {"purchase_price": 320000, "monthly_rent": 3500}, "use_llm": False})
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_review_pending_pdf_and_report_history(seeded_client):
    client, _ = seeded_client
    run = new_run(client)
    rid = run["id"]
    assert run["review_status"] == "pending_human_review"
    assert client.get(f"/api/v1/agent-analyses/{rid}/reviews").json() == []
    assert client.get("/api/v1/properties/DFW-001/reports").json()[0]["review_status"] == "pending_human_review"
    pdf = client.get(f"/api/v1/agent-analyses/{rid}/report.pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-")
    extracted = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf.content)).pages)
    for snippet in ["PENDING HUMAN REVIEW", "DFW-001", "49.3/100", "$3,500.00", "COMP-001", "UNSUPPORTED_RENT_PREMIUM"]:
        assert snippet in extracted, snippet
    assert "synthetic" in extracted.lower()
    assert pdf.headers["cache-control"] == "no-store"


def test_approval_persisted_and_immutable(seeded_client):
    client, factory = seeded_client
    run = new_run(client)
    rid = run["id"]
    with factory() as db:
        before = db.get(AgentExecution, rid).report_snapshot.copy()
        input_before = db.get(AnalysisRun, run["analysis_id"]).input_snapshot.copy()
    action = client.post(f"/api/v1/agent-analyses/{rid}/reviews", json={
        "decision": "approved", "reviewer": "Demo Analyst", "notes": "Approved as screening report only."})
    assert action.status_code == 201, action.text
    assert action.json()["version"] == 1
    assert client.get(f"/api/v1/agent-analyses/{rid}").json()["review_status"] == "approved"
    assert client.get("/api/v1/properties/DFW-001/reports").json()[0]["review_status"] == "approved"
    assert len(client.get(f"/api/v1/agent-analyses/{rid}/reviews").json()) == 1
    duplicate = client.post(f"/api/v1/agent-analyses/{rid}/reviews", json={
        "decision": "rejected", "reviewer": "Demo Analyst", "notes": "Contradictory second decision"})
    assert duplicate.status_code == 409
    pdf = client.get(f"/api/v1/agent-analyses/{rid}/report.pdf")
    text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf.content)).pages)
    assert "APPROVED" in text
    assert "Demo Analyst" in text
    with factory() as db:
        assert db.get(AgentExecution, rid).report_snapshot == before
        assert db.get(AnalysisRun, run["analysis_id"]).input_snapshot == input_before
        assert db.scalar(select(InvestmentReview).where(InvestmentReview.execution_id == rid)) is not None


@pytest.mark.parametrize("decision", ["rejected", "revision_requested"])
def test_review_decline_requires_notes_and_new_analysis(seeded_client, decision):
    client, _ = seeded_client
    run = new_run(client)
    endpoint = f"/api/v1/agent-analyses/{run['id']}/reviews"
    assert client.post(endpoint, json={"decision": decision, "reviewer": "Demo Analyst"}).status_code == 422
    submitted = client.post(endpoint, json={"decision": decision, "reviewer": "Demo Analyst", "notes": "Review the rent assumption"})
    assert submitted.status_code == 201
    assert client.get(endpoint).json()[0]["decision"] == decision
    second = new_run(client)
    assert second["id"] != run["id"]
    assert second["review_status"] == "pending_human_review"


def test_invalid_or_failed_execution_cannot_be_reviewed_or_exported(seeded_client, monkeypatch):
    client, factory = seeded_client
    assert client.post("/api/v1/agent-analyses/MISSING/reviews", json={
        "decision": "approved", "reviewer": "Demo Analyst"}).status_code == 404
    assert client.get("/api/v1/agent-analyses/MISSING/report.pdf").status_code == 404
    with factory() as db:
        failed = AgentExecution(id="failed-run", analysis_id="missing", status="failed", execution_mode="failed", total_tokens=0)
        # Create a real parent record by running a normal analysis first.
    run = new_run(client)
    with factory() as db:
        rec = db.get(AgentExecution, run["id"])
        rec.status = "failed"
        db.commit()
    assert client.post(f"/api/v1/agent-analyses/{run['id']}/reviews", json={
        "decision": "approved", "reviewer": "Demo Analyst"}).status_code == 409
    assert client.get(f"/api/v1/agent-analyses/{run['id']}/report.pdf").status_code == 409
    assert client.post(f"/api/v1/agent-analyses/{run['id']}/reviews", json={
        "decision": "approved", "reviewer": "A"}).status_code == 422
    assert client.post(f"/api/v1/agent-analyses/{run['id']}/reviews", json={
        "decision": "approved", "reviewer": "Demo Analyst", "notes": "x" * 2100}).status_code == 422


def test_optional_archive_uses_frozen_evidence_and_preserves_pdf(seeded_client, monkeypatch):
    from app.api import reviews
    client, _ = seeded_client
    run = new_run(client)
    rid = run['id']
    monkeypatch.setenv('ARTIFACT_STORAGE', 'local')
    assert client.post(f'/api/v1/agent-analyses/{rid}/archive').status_code == 409
    assert client.get(f'/api/v1/agent-analyses/{rid}/report.pdf').status_code == 200
    calls = []
    class Archive:
        def archive(self, run_id, version, pdf, evidence):
            calls.append((run_id, version, pdf, evidence))
            return {'pdf_key': 'private-report.pdf', 'evidence_key': 'private-evidence.json'}
    monkeypatch.setattr(reviews.S3Archive, 'from_env', lambda: Archive())
    response = client.post(f'/api/v1/agent-analyses/{rid}/archive')
    assert response.status_code == 201, response.text
    assert calls[0][0] == rid and calls[0][1] == 0
    assert calls[0][2].startswith(b'%PDF-')
    assert calls[0][3]['property']['id'] == 'DFW-001'
    assert len(calls[0][3]['comparables']) == 4
    assert client.post(f'/api/v1/agent-analyses/{rid}/reviews', json={
        'decision': 'approved', 'reviewer': 'Demo Analyst'}).status_code == 201
    assert client.post(f'/api/v1/agent-analyses/{rid}/archive').json()['review_version'] == 1
    assert calls[1][1] == 1
    def fail():
        raise ConnectionError('sensitive provider details')
    monkeypatch.setattr(reviews.S3Archive, 'from_env', fail)
    failed = client.post(f'/api/v1/agent-analyses/{rid}/archive')
    assert failed.status_code == 503 and 'sensitive' not in failed.text
    assert client.get(f'/api/v1/agent-analyses/{rid}/report.pdf').status_code == 200
