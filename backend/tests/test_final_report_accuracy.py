"""Regression tests for final portfolio reporting accuracy and single-agent wording."""
from io import BytesIO
from datetime import datetime, timezone
from pypdf import PdfReader
from app.graph.workflow import run_workflow
from app.services.pdf_reports import create_investment_pdf
from test_single_analyst_workflow import case


def test_summary_does_not_confuse_downside_cash_flow_with_rent_gap(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    prop, comparables, inputs = case(3500)
    run = run_workflow(prop, comparables, inputs, use_llm=False, due_diligence=True)
    report = run["report"]
    summary = report["summary"]
    assert "${:,.0f}/month above".format(1100) in summary
    assert "${:,.0f}/month".format(2400) in summary
    assert "-$81.23" in summary
    assert "rent is $81.23 below" not in summary
    assert report["recommendation"] == "requires_further_review"


def test_pdf_has_single_analyst_wording_and_verified_summary(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    prop, comparables, inputs = case(3500)
    run = run_workflow(prop, comparables, inputs, use_llm=False, due_diligence=True)
    report = run["report"]
    pdf = create_investment_pdf(
        execution_id="final-cleanup-test", analysis_id="final-analysis-test",
        report=report, property_snapshot=prop, financial_inputs=inputs,
        financial_metrics=report["financial"], created_at=datetime.now(timezone.utc))
    text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)
    assert "Evidence consistency review" in text
    assert "Evidence review outcome" in text
    assert "No independent source verification performed" in text
    assert "rent is $81.23 below" not in text
    assert "$1,100/month" in text
