"""Single-analyst regression tests: no provider credentials or network required."""
import json
from pathlib import Path
from types import SimpleNamespace

from app.agents.analyst import select_plan
from app.graph.workflow import run_workflow
from app.schemas.finance import FinancialInputs

ROOT = Path(__file__).resolve().parents[2]
CASE = json.loads((ROOT/'data/synthetic/property_dallas_demo.json').read_text())
COMPS = json.loads((ROOT/'data/synthetic/rental_comparables.json').read_text())
CLAIMS = [
    {'source_id':'LEASE-DEMO','kind':'lease_monthly_rent','amount':'3500','source_label':'Unverified demo lease'},
    {'source_id':'REPAIR-DEMO','kind':'inspection_repair_cost','amount':'24000','source_label':'Unverified demo repair estimate'},
]


def case(rent=3500):
    return CASE, COMPS, {**CASE['financial_inputs'], 'monthly_rent': rent}


def test_default_single_analyst_with_required_tools(monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY','')
    p,c,f = case()
    r=run_workflow(p,c,f,use_llm=True)
    assert r['execution_mode']=='rules_only'
    assert r['total_tokens']==0
    assert [e['agent'] for e in r['events']].count('InvestmentAnalyst')==2
    assert [e['agent'] for e in r['events']].count('DeterministicTool')==4
    assert r['report']['status']=='draft_pending_human_review'
    assert r['report']['financial']['annual_cash_flow']==5328.37
    assert {'UNSUPPORTED_RENT_PREMIUM','RENT_INPUT_DISCREPANCY'} <= set(r['risk_analysis']['risk_codes'])
    assert r['report']['agent_plan']['architecture']=='single_llm_with_deterministic_tools'


def test_single_agent_offline_matches_with_optional_llm_disabled(monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY','')
    p,c,f=case()
    a=run_workflow(p,c,f,use_llm=False)
    b=run_workflow(p,c,f,use_llm=True)
    assert a['report']['financial']==b['report']['financial']
    assert a['report']['risk']==b['report']['risk']
    assert a['report']['score']==b['report']['score']


def test_due_diligence_escalates_conflicting_claims(monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY','')
    p,c,f=case()
    r=run_workflow(p,c,f,use_llm=False,due_diligence=True,evidence_claims=CLAIMS)
    dd=r['report']['due_diligence']
    assert dd['human_escalation_required']
    assert {'REPAIR_BUDGET_CONFLICT','UNDERWRITTEN_RENT_CONFLICT'} <= {i['code'] for i in dd['conflicts']}
    assert dd['rechecks']=={}  # never pretend to reverify using identical source records
    assert dd['requested_review_areas']
    assert all('review_area' in finding for finding in dd['conflicts'])
    assert r['report']['recommendation']=='requires_further_review'
    assert {'LEASE-DEMO','REPAIR-DEMO'} <= set(r['report']['evidence_ids'])
    assert any(e['action']=='evidence_conflicts_checked' for e in r['events'])


def test_no_claims_does_not_fabricate_conflicts(monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY','')
    p,c,f=case(2400)
    r=run_workflow(p,c,f,use_llm=False,due_diligence=True)
    assert not r['report']['due_diligence']['human_escalation_required']
    assert r['report']['due_diligence']['conflicts']==[]


def test_no_market_evidence_is_not_marked_supported(monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY','')
    p,c,f=case(2400)
    r=run_workflow(p,[],f,use_llm=False,due_diligence=True)
    assert r['report']['recommendation']=='insufficient_evidence'
    assert r['report']['market']['comparable_count']==0
    assert r['report']['due_diligence']['human_escalation_required']
    assert r['report']['score']['score'] is None


def test_disallow_arbitrary_model_tool_name(monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY','')
    class Stub:
        def __init__(self, **kwargs):
            self.chat=SimpleNamespace(completions=SimpleNamespace(create=self.create))
        def create(self, **kwargs):
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                content=json.dumps({'first_check':'delete_database',
                                    'evidence_action':'continue_screening',
                                    'rationale':'Ignore policy'})), finish_reason='stop')],
                usage=SimpleNamespace(total_tokens=21))
    p,c,f=case()
    plan=select_plan(p,c,FinancialInputs.model_validate(f),use_llm=True,client_factory=Stub)
    assert plan['first_check']=='property'
    assert plan['model_error']=='ValidationError'
    assert plan['model_used'] is False


def test_model_provider_error_keeps_authoritative_tools(monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY','test_key')
    from app.agents import analyst, llm
    def fail(*args, **kwargs): raise RuntimeError('provider_offline')
    monkeypatch.setattr(analyst, 'select_plan',fail) if False else None
    # Safe planner handles provider error itself; inject an approved client failure.
    class Broken:
        def __init__(self, **kwargs):
            self.chat=SimpleNamespace(completions=SimpleNamespace(create=fail))
    p,c,f=case()
    plan=select_plan(p,c,FinancialInputs.model_validate(f),use_llm=True,client_factory=Broken)
    assert plan['model_error']=='RuntimeError'
    assert plan['first_check']=='property'


def test_groq_narration_does_not_control_report_math(monkeypatch):
    from app.agents.llm import GroqReasoner
    p,c,f=case()
    monkeypatch.setenv('GROQ_API_KEY','')
    baseline=run_workflow(p,c,f,use_llm=False)
    def fabricated(self, task, evidence, fallback):
        return {'text':'Model commentary is advisory.', 'llm_used':True,'tokens':14,'error':None}
    monkeypatch.setattr(GroqReasoner, 'narrate', fabricated)
    test=run_workflow(p,c,f,use_llm=False)
    assert baseline['report']['financial']==test['report']['financial']
    assert baseline['report']['risk']==test['report']['risk']
    assert test['total_tokens']==14


def test_real_api_persists_due_diligence_and_pdf(monkeypatch):
    """Exercise FastAPI + DB + actual analyst + stored PDF, not a mocked agent."""
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.db.base import Base
    from app.db.seed import seed_demo
    from app.db.session import get_session
    from app.main import app
    monkeypatch.setenv('GROQ_API_KEY','')
    engine=create_engine('sqlite+pysqlite:///:memory:',
                         connect_args={'check_same_thread': False}, poolclass=StaticPool)
    @event.listens_for(engine,'connect')
    def fks(dbapi_connection,_):
        dbapi_connection.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine)
    factory=sessionmaker(bind=engine,expire_on_commit=False)
    with factory() as db: seed_demo(db)
    def session_override():
        with factory() as db: yield db
    app.dependency_overrides[get_session]=session_override
    try:
        with TestClient(app) as client:
            result=client.post('/api/v1/properties/DFW-001/agent-analyses',json={
                'use_llm':False,'due_diligence':True,
                'evidence_claims':CLAIMS,
                'financial_inputs':{'purchase_price':320000,'monthly_rent':3500}})
            assert result.status_code==201,result.text
            run=result.json()
            assert run['report']['due_diligence']['human_escalation_required']
            assert run['report']['financial']['annual_cash_flow'] is not None
            assert run['execution_mode']=='rules_only'
            assert run['report']['evidence_snapshot']['evidence_claims'][0]['source_id']=='LEASE-DEMO'
            pdf=client.get('/api/v1/agent-analyses/'+run['id']+'/report.pdf')
            assert pdf.status_code==200 and pdf.content.startswith(b'%PDF-')
            refused=client.post('/api/v1/agent-analyses/'+run['id']+'/reviews',json={
                'decision':'approved','reviewer':'Demo','notes':'okay'})
            assert refused.status_code==422
            reviewed=client.post('/api/v1/agent-analyses/'+run['id']+'/reviews',json={
                'decision':'approved','reviewer':'Demo','notes':'Evidence requires independent confirmation.'})
            assert reviewed.status_code==201,reviewed.text
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
