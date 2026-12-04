"""Single AI Investment Analyst + deterministic screening tools.

One LLM identity can issue a bounded plan and summarize the tool results. There is
no delegated LLM roles or unbounded execution. Every essential
calculation, evidence check and guardrail runs deterministically even if the
provider is unavailable. The API and report schema remain backward-compatible.
"""
from __future__ import annotations
from time import perf_counter
import os

from app.agents.analyst import select_plan
from app.agents.llm import GroqReasoner
from app.schemas.finance import FinancialInputs
from app.tools.property import inspect_property
from app.tools.market import assess_comparables
from app.tools.finance import run_financial_tool
from app.tools.risk import assess_risks
from app.services.due_diligence import challenge_evidence, reconcile
from app.services.report_builder import build_draft_report


def _event(agent: str, action: str, started: float, details: dict, *,
           llm_used: bool = False, tokens: int = 0, error: str | None = None) -> dict:
    return {"agent": agent, "action": action,
            "elapsed_ms": round((perf_counter() - started) * 1000, 2),
            "details": details, "llm_used": bool(llm_used),
            "tokens": int(tokens), "model_error": error}


def run_workflow(property_record: dict, comparables: list[dict], financial_inputs: dict,
                 *, use_llm: bool = True, due_diligence: bool = False,
                 evidence_claims: list[dict] | None = None) -> dict:
    """Run one AI analyst with a finite tool allowlist and required verification.

    The optional LLM orders two safe evidence checks and explains bounded outputs.
    Python owns evidence selection, finance, risk policy and final report status.
    """
    inputs = FinancialInputs.model_validate(financial_inputs)
    normalized = inputs.model_dump(mode="json")
    state: dict = {"property_record": property_record, "comparables": comparables,
                   "financial_inputs": normalized, "evidence_claims": evidence_claims or [],
                   "events": []}
    events = state["events"]
    started = perf_counter()
    plan = select_plan(property_record, comparables, inputs,
                       use_llm=bool(use_llm and os.getenv("GROQ_API_KEY", "").strip()))
    checks = [plan["first_check"], "market" if plan["first_check"] == "property" else "property"]
    state["analysis_plan"] = {"checks": checks + ["finance", "risk", "evidence_validation"],
                              "rationale": plan["rationale"],
                              "evidence_action": plan["effective_evidence_action"],
                              "architecture": "single_llm_with_deterministic_tools"}
    events.append(_event("InvestmentAnalyst", "planned_checks", started,
                         {"checks": checks, "evidence_action": plan["effective_evidence_action"],
                          "guardrail_override": plan["guardrail_override"]},
                         llm_used=plan["model_used"], tokens=plan["model_tokens"],
                         error=plan["model_error"]))

    # These tools are mandatory regardless of the model's requested order.
    for tool in checks:
        started = perf_counter()
        if tool == "property":
            out = inspect_property(property_record, normalized)
            state["property_analysis"] = out
            details = {"tool": "inspect_property", "warnings": out["warnings"],
                       "evidence_ids": out["evidence_ids"]}
        else:
            out = assess_comparables(property_record, comparables, inputs.monthly_rent)
            state["market_analysis"] = out
            details = {"tool": "assess_comparables", "comparable_count": out["comparable_count"],
                       "evidence_ids": out["comparable_ids"], "warnings": out["warnings"]}
        events.append(_event("DeterministicTool", tool + "_checked", started, details))

    started = perf_counter()
    state["financial_analysis"] = run_financial_tool(inputs)
    events.append(_event("DeterministicTool", "financial_metrics_calculated", started,
                         {"tool": "run_financial_tool", "metrics_verified": True}))

    started = perf_counter()
    state["risk_analysis"] = assess_risks(inputs, state["financial_analysis"],
                                          state["market_analysis"], state["property_analysis"])
    risk_codes = state["risk_analysis"]["risk_codes"]
    events.append(_event("DeterministicTool", "risk_rules_checked", started,
                         {"tool": "assess_risks", "risk_codes": risk_codes}))

    if due_diligence:
        started = perf_counter()
        findings = challenge_evidence(state)
        # No artificial agent rechecks against identical records; only true
        # independently verified documents may clear material conflicts.
        state["reconciliation"] = reconcile(findings, {})
        events.append(_event("EvidenceValidator", "evidence_conflicts_checked", started,
                             {"conflict_codes": [f["code"] for f in findings["conflicts"]],
                              "human_escalation_required": state["reconciliation"]["human_escalation_required"]}))

    median = state["market_analysis"].get("rent_median")
    state["market_analysis"]["commentary"] = (
        "Synthetic comparable median: $" + format(median, ",.0f") +
        "; this is not a verified market rent." if median is not None else
        "Insufficient comparable evidence for a supported rental estimate.")
    fallback = ("Preliminary rule-based findings: " + ", ".join(risk_codes) + ".") if risk_codes else (
        "No predefined risk flags were triggered; human review is still required.")
    if due_diligence and state["reconciliation"]["human_escalation_required"]:
        fallback += " Unresolved evidence conflicts require human verification."

    started = perf_counter()
    llm = GroqReasoner(use_llm).narrate(
        "Explain only the supplied verified rule flags. Do not override finance, "
        "evidence checks, risk codes, or the human-review requirement.",
        {"risk_codes": risk_codes, "market_warnings": state["market_analysis"]["warnings"],
         "downside_cash_flow": state["risk_analysis"]["downside_scenario"].get("annual_cash_flow"),
         "evidence_conflicts": [c["code"] for c in state.get("reconciliation", {}).get("conflicts", [])]},
        fallback)
    state["risk_summary"] = llm["text"]
    events.append(_event("InvestmentAnalyst", "summarized_grounded_findings", started,
                         {"narrative_advisory_only": True}, llm_used=llm["llm_used"],
                         tokens=llm["tokens"], error=llm["error"]))

    started = perf_counter()
    state["report"] = build_draft_report(state)
    events.append(_event("ReportVerifier", "verified_draft_report", started,
                         {"status": state["report"]["status"],
                          "recommendation": state["report"]["recommendation"],
                          "evidence_ids": state["report"]["evidence_ids"]}))

    model_errors = any(e["model_error"] for e in events)
    model_used = any(e["llm_used"] for e in events)
    state["execution_mode"] = "degraded_rules" if model_errors else ("groq" if model_used else "rules_only")
    state["total_tokens"] = sum(e["tokens"] for e in events)
    return state
