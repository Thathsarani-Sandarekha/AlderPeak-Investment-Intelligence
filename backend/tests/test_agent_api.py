"""SQLite route/persistence test; graph itself is tested separately when installed."""
import json
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
import pytest

from app.main import app
from app.db.base import Base
from app.db.session import get_session
from app.db.seed import seed_demo
from app.graph import workflow


@pytest.fixture
def client_with_data(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'analysis_api.sqlite').as_posix()}")
    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(connection, _):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
    Base.metadata.create_all(engine)
    sessionmaker_ = sessionmaker(bind=engine, expire_on_commit=False)
    with sessionmaker_() as db:
        seed_demo(db)

    def override_db():
        with sessionmaker_() as db:
            yield db
    app.dependency_overrides[get_session] = override_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_agent_endpoint_validates_property_and_finance(client_with_data):
    response = client_with_data.post('/api/v1/properties/NO-PROP/agent-analyses',
                  json={'financial_inputs': {'purchase_price':320000, 'monthly_rent':2400}})
    assert response.status_code == 404
    response = client_with_data.post('/api/v1/properties/DFW-001/agent-analyses',
                  json={'financial_inputs': {'purchase_price':-10, 'monthly_rent':2400}})
    assert response.status_code == 422
    assert client_with_data.get('/api/v1/agent-analyses/not-found').status_code == 404


def test_agent_execution_persists_real_result_and_trace_fields(client_with_data, monkeypatch):
    def mock_run(prop, comps, inputs, *, use_llm):
        assert prop['id'] == 'DFW-001'
        assert len(comps) == 4
        assert inputs['monthly_rent'] == '3500'
        assert not use_llm
        return {'execution_mode':'rules_only', 'total_tokens':0,
                'report': {'status':'draft_pending_human_review', 'score':{'score':25}},
                'events':[{'agent':'InvestmentAnalyst','action':'delegated','elapsed_ms':1.2,
                           'details':{'tasks':['property','market']}, 'llm_used':False,
                           'tokens':0,'model_error':None}]}
    monkeypatch.setattr(workflow, 'run_workflow', mock_run)
    data={'financial_inputs':{'purchase_price':320000,'monthly_rent':3500},'use_llm':False}
    response=client_with_data.post('/api/v1/properties/DFW-001/agent-analyses', json=data)
    assert response.status_code==201, response.text
    body=response.json()
    assert body['status']=='completed'
    assert body['execution_mode']=='rules_only'
    assert body['events'][0]['agent']=='InvestmentAnalyst'
    assert body['report']['score']['score']==25
    saved=client_with_data.get('/api/v1/agent-analyses/'+body['id'])
    assert saved.status_code==200
    assert saved.json()['events']==body['events']
    assert len(client_with_data.get('/api/v1/properties/DFW-001/agent-analyses').json())==1
    analysis=client_with_data.get('/api/v1/analyses/'+body['analysis_id'])
    assert analysis.status_code==200
    assert float(analysis.json()['financial_inputs']['monthly_rent'])==3500


def test_failure_status_is_persisted_safely(client_with_data, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError('DO NOT SHOW SECRET VALUE')
    monkeypatch.setattr(workflow, 'run_workflow', fail)
    response=client_with_data.post('/api/v1/properties/DFW-001/agent-analyses',
                                   json={'financial_inputs':{'purchase_price':320000,'monthly_rent':2400}})
    assert response.status_code==503
    assert 'DO NOT SHOW SECRET' not in response.text
    executions=client_with_data.get('/api/v1/properties/DFW-001/agent-analyses').json()
    assert executions[0]['status']=='failed'
    assert executions[0]['error_code']=='RuntimeError'


