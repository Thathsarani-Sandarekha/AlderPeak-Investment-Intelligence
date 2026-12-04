"""Portfolio policy-conformance evaluation for AlderPeak single-analyst application.

This evaluator uses an independent float-based finance oracle and a separately
coded, published screening policy. All scenarios are synthetic, constructed and
labeled using those policies, NOT independently labeled by investment experts.
No live market prices or authenticated documents are evaluated.

Run at the repository root:
    set PYTHONPATH=backend
    python evals/run_portfolio_evaluation.py
Optional bounded live model check (consumes Groq tokens):
    python evals/run_portfolio_evaluation.py --groq --max-live 3
"""
from __future__ import annotations
import argparse
import copy
import json
import math
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / "backend"))

from app.graph.workflow import run_workflow
from app.schemas.finance import FinancialInputs

BASE_PROP = json.loads((ROOT / "data/synthetic/property_dallas_demo.json").read_text(encoding="utf-8"))
BASE_COMPS = json.loads((ROOT / "data/synthetic/rental_comparables.json").read_text(encoding="utf-8"))

# Test cases use a synthetic base record. This list is intentionally frozen and
# diverse; labels below come from the independent rule and finance oracle.
CASES = [
    ("baseline_market_rent", {}),
    ("market_premium_3500", {"rent": 3500}),
    ("premium_boundary_3000", {"rent": 3000}),
    ("premium_over_boundary_3001", {"rent": 3001}),
    ("range_boundary_2805", {"rent": 2805}),
    ("range_over_boundary_2806", {"rent": 2806}),
    ("high_rent_5000", {"rent": 5000}),
    ("low_rent_1200", {"rent": 1200}),
    ("zero_rent", {"rent": 0}),
    ("rent_3200", {"rent": 3200}),
    ("rent_2401", {"rent": 2401}),
    ("rent_2300", {"rent": 2300}),
    ("high_vacancy", {"rent": 4000, "finance": {"vacancy_pct": 30}}),
    ("all_cash", {"rent": 5000, "finance": {"down_payment_pct": 100}}),
    ("high_interest", {"finance": {"annual_interest_rate_pct": 11.5}}),
    ("high_hoa", {"finance": {"monthly_hoa": 800}}),
    ("high_tax", {"finance": {"annual_property_tax": 15000}}),
    ("other_income", {"finance": {"other_monthly_income": 1500}}),
    ("purchase_price_mismatch", {"property": {"asking_price": 300000}}),
    ("listed_rent_mismatch", {"property": {"estimated_monthly_rent": 3500}}),
    ("no_comparables", {"comps": "none"}),
    ("one_comparable", {"comps": "one"}),
    ("two_comparables", {"comps": "two"}),
    ("three_comparables", {"comps": "three"}),
    ("wrong_city_comparables", {"comps": "wrong_city"}),
    ("wrong_bedroom_comparables", {"comps": "wrong_beds"}),
    ("wrong_state_comparables", {"comps": "wrong_state"}),
    ("one_wrong_city_comparable", {"comps": "one_wrong_city"}),
    ("two_outsize_comparables", {"comps": "two_outsize"}),
    ("duplicate_evidence_id", {"comps": "duplicate_id"}),
    ("invalid_negative_comp_rent", {"comps": "negative_comp"}),
    ("invalid_zero_comp_rent", {"comps": "zero_comp"}),
    ("inspection_cost_24000", {"claims": [("inspection_repair_cost", 24000)]}),
    ("inspection_cost_boundary_16000", {"claims": [("inspection_repair_cost", 16000)]}),
    ("inspection_cost_16001", {"claims": [("inspection_repair_cost", 16001)]}),
    ("lease_claim_3500", {"claims": [("lease_monthly_rent", 3500)]}),
    ("lease_claim_2600", {"claims": [("lease_monthly_rent", 2600)]}),
    ("lease_claim_2400", {"claims": [("lease_monthly_rent", 2400)]}),
    ("combined_high_rent_and_repair", {"rent": 3500,
      "claims": [("lease_monthly_rent", 3500), ("inspection_repair_cost", 24000)]}),
    ("zero_interest_high_rent", {"rent": 5000, "finance": {"annual_interest_rate_pct": 0}}),
]

# This is an independent reimplementation of the published policies, not a
# prediction benchmark. It explicitly models conditions chosen by the test author.
def finance_oracle(inputs: dict) -> dict:
    x = {k: float(v) for k, v in inputs.items()}
    income = x["monthly_rent"] * 12
    vacancy = income * x.get("vacancy_pct", 5) / 100
    effective_rent = income - vacancy
    effective = effective_rent + x.get("other_monthly_income", 0) * 12
    management = effective_rent * x.get("property_management_pct", 8) / 100
    expenses = (x.get("annual_property_tax", 0) + x.get("annual_insurance", 0)
                + x.get("annual_maintenance", 0) + management
                + (x.get("monthly_hoa", 0) + x.get("monthly_owner_utilities", 0)) * 12
                + x.get("annual_other_operating_expenses", 0))
    noi = effective - expenses
    price = x["purchase_price"]
    principal = price * (1 - x.get("down_payment_pct", 25) / 100)
    rate = x.get("annual_interest_rate_pct", 6.75) / 1200
    months = int(x.get("loan_term_years", 30) * 12)
    if principal == 0:
        payment = 0
    elif rate == 0:
        payment = principal / months
    else:
        power = (1 + rate)**months
        payment = principal * rate * power / (power - 1)
    debt = payment * 12
    reserve = x.get("annual_capex_reserve", 0)
    cash = noi - debt - reserve
    invested = price * x.get("down_payment_pct", 25) / 100 + x.get("closing_costs", 0) + x.get("upfront_renovation", 0) + x.get("initial_cash_reserve", 0)
    return {"effective_gross_income": effective, "net_operating_income": noi,
            "cap_rate_pct": 100*noi/price, "annual_debt_service": debt,
            "annual_cash_flow": cash, "cash_on_cash_pct": 100*cash/invested if invested else None,
            "dscr": noi/debt if debt else None, "total_operating_expenses": expenses,
            "loan_amount": principal, "monthly_debt_service": payment}


def relevant(comps: list[dict], prop: dict) -> list[dict]:
    psize = int(prop["interior_sqft"])
    matches = [x for x in comps if x.get("bedrooms") == prop["bedrooms"]
        and abs(x["interior_sqft"] - psize)/psize <= 0.30
        and x["location"].lower().startswith(prop["city"].lower()+",")
        and prop["state"].lower() in [q.strip() for q in x["location"].lower().split(",")]]
    return sorted(matches, key=lambda x: (abs(x["interior_sqft"] - psize), x["id"]))[:10]


def make_case(spec: dict) -> tuple[dict, list[dict], dict, list[dict]]:
    p, cs = copy.deepcopy(BASE_PROP), copy.deepcopy(BASE_COMPS)
    p.update(spec.get("property", {}))
    inputs = copy.deepcopy(p["financial_inputs"])
    inputs.update(spec.get("finance", {}))
    if "rent" in spec: inputs["monthly_rent"] = spec["rent"]
    config = spec.get("comps")
    if config == "none": cs = []
    elif config == "one": cs = cs[:1]
    elif config == "two": cs = cs[:2]
    elif config == "three": cs = cs[:3]
    elif config == "wrong_city":
        for c in cs: c["location"] = "Austin, TX, USA"
    elif config == "wrong_beds":
        for c in cs: c["bedrooms"] = 5
    elif config == "wrong_state":
        for c in cs: c["location"] = "Dallas, FL, USA"
    elif config == "one_wrong_city": cs[0]["location"] = "Austin, TX, USA"
    elif config == "two_outsize":
        for c in cs[:2]: c["interior_sqft"] = 3500
    elif config == "duplicate_id": cs[0]["id"] = cs[1]["id"]
    elif config == "negative_comp": cs[0]["monthly_rent"] = -10
    elif config == "zero_comp": cs[0]["monthly_rent"] = 0
    claims = [{"source_id": f"CLAIM-{i+1}", "source_label": "Synthetic user-entered claim",
               "kind": kind, "amount": amount} for i, (kind, amount) in enumerate(spec.get("claims", []))]
    return p, cs, inputs, claims


def expected_labels(p: dict, comps: list[dict], fin: dict, claims: list[dict]):
    """Rule policy oracle (same published thresholds, independent implementation)."""
    m = finance_oracle(fin)
    selected = relevant(comps, p)
    usable = len({c["id"] for c in selected}) >= 3 and all(float(c["monthly_rent"]) > 0 for c in selected) and len({c["id"] for c in selected}) == len(selected)
    rents = [float(c["monthly_rent"]) for c in selected]
    mid = median(rents) if rents else None
    risk = set()
    if m["annual_cash_flow"] < -0.005: risk.add("NEGATIVE_CASH_FLOW")
    if m["dscr"] is not None and m["dscr"] < 1.2 - 1e-6: risk.add("LOW_DSCR")
    if rents and float(fin["monthly_rent"]) > max(rents)*1.10 + 1e-6:
        risk.add("UNSUPPORTED_RENT_PREMIUM")
    if len(selected) < 3: risk.update(("INSUFFICIENT_RENT_EVIDENCE", "DATA_QUALITY"))
    if float(fin["purchase_price"]) != float(p["asking_price"]): risk.add("PRICE_INPUT_DISCREPANCY")
    if p.get("estimated_monthly_rent") is not None and float(fin["monthly_rent"]) != float(p["estimated_monthly_rent"]): risk.add("RENT_INPUT_DISCREPANCY")
    down_inputs = dict(fin)
    down_inputs["monthly_rent"] = round(float(fin["monthly_rent"])*0.9, 2)
    down_inputs["vacancy_pct"] = min(100, float(fin.get("vacancy_pct", 5)) + 5)
    if finance_oracle(down_inputs)["annual_cash_flow"] < -0.005:
        risk.add("DOWNSIDE_NEGATIVE_CASH_FLOW")
    conflict = set()
    if not usable:
        conflict.add("MARKET_EVIDENCE_GAP")
    else:
        rent = float(fin["monthly_rent"])
        if rent > mid*1.25+1e-6: conflict.add("UNDERWRITTEN_RENT_CONFLICT")
        if p.get("estimated_monthly_rent") is not None and float(p["estimated_monthly_rent"]) > mid*1.25+1e-6:
            conflict.add("LISTING_RENT_CONFLICT")
    for c in claims:
        amount = float(c["amount"])
        if c["kind"] == "lease_monthly_rent" and usable:
            if amount > mid*1.25+1e-6: conflict.add("LEASE_VS_MARKET_RENT")
            elif amount != float(fin["monthly_rent"]): conflict.add("LEASE_VS_UNDERWRITING")
        if c["kind"] == "inspection_repair_cost":
            if amount > max(float(fin.get("upfront_renovation", 0)), float(fin["purchase_price"])*0.05) + 1e-6:
                conflict.add("REPAIR_BUDGET_CONFLICT")
    return risk, conflict, m, selected


def f1_stats(counts: Counter):
    tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
    precision = tp/(tp+fp) if (tp+fp) else (1.0 if fn == 0 else 0.0)
    recall = tp/(tp+fn) if (tp+fn) else 1.0
    f1 = 2*precision*recall/(precision+recall) if precision+recall else 0.0
    return {"tp": tp, "fp": fp, "fn": fn,
            "precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--groq", action="store_true", help="also run a few live Groq cases (API key required)")
    parser.add_argument("--max-live", type=int, default=3)
    parser.add_argument("--output", default="evals/results/screening_evaluation.json")
    args=parser.parse_args()
    # Always set an empty key for the offline baseline; live mode is opt-in.
    real_key=os.getenv("GROQ_API_KEY", "")
    if not args.groq: os.environ["GROQ_API_KEY"]=""
    case_results=[]; risk_counts=Counter(); conflict_counts=Counter()
    finan_errs=[]; finan_samples=0; errors_by_metric={}
    success=0; exact_risk=0; exact_conflict=0; escalation_counts=Counter()
    citation_good=0; citation_total=0; orphan_citations=[]
    precision_thresholds={"cap_rate_pct":0.025,"cash_on_cash_pct":0.025,"dscr":0.025}
    live_results=[]

    for idx,(case_name,spec) in enumerate(CASES):
        prop,comps,fin,claims=make_case(spec)
        gold_risk,gold_conflict,ref,expected_comps=expected_labels(prop,comps,fin,claims)
        began=perf_counter()
        try:
            state=run_workflow(prop,comps,fin,use_llm=False,due_diligence=True,evidence_claims=claims)
            elapsed=perf_counter()-began
            risk=set(state["risk_analysis"]["risk_codes"])
            conflict=set(x["code"] for x in state["report"]["due_diligence"]["conflicts"])
            report=state["report"]
            valid=report["status"]=="draft_pending_human_review" and bool(report["summary"]) and len(state["events"])>=8
            if valid:success+=1
            risk_counts["tp"]+=len(risk & gold_risk);risk_counts["fp"]+=len(risk-gold_risk);risk_counts["fn"]+=len(gold_risk-risk)
            conflict_counts["tp"]+=len(conflict & gold_conflict);conflict_counts["fp"]+=len(conflict-gold_conflict);conflict_counts["fn"]+=len(gold_conflict-conflict)
            exact_risk += risk==gold_risk
            exact_conflict += conflict==gold_conflict
            escalation_expected=bool(gold_conflict)
            escalation_actual=bool(report["due_diligence"]["human_escalation_required"])
            escalation_counts["tp"]+=escalation_expected and escalation_actual
            escalation_counts["fp"]+=not escalation_expected and escalation_actual
            escalation_counts["fn"]+=escalation_expected and not escalation_actual
            # Independent finance benchmark compares values to conventional float math
            # with small tolerances for Decimal vs binary floating rounding.
            finance=report["financial"]
            f_errors={}
            for field,number in ref.items():
                if number is None:
                    if finance[field] is not None:f_errors[field]={"expected":None,"actual":finance[field]}
                    continue
                error=abs(float(finance[field])-number)
                finan_errs.append(error);finan_samples+=1
                errors_by_metric.setdefault(field,[]).append(error)
                if error > precision_thresholds.get(field,0.025):
                    f_errors[field]={"expected":round(number,5),"actual":finance[field],"absolute_error":round(error,5)}
            ids={prop["id"]} | {c["id"] for c in comps} | {c["source_id"] for c in claims}
            tool_ids={"financial-tool","downside-financial-tool"}
            cited=set(report.get("evidence_ids",[]))
            # Also account for individual findings rather than only final union.
            all_refs=list(report.get("evidence_ids",[]))
            for finding in state["risk_analysis"]["findings"]: all_refs+=finding.get("evidence_ids",[])
            for finding in report["due_diligence"]["conflicts"]: all_refs+=finding.get("evidence_ids",[])
            for citation in all_refs:
                citation_total+=1
                if citation in ids | tool_ids: citation_good+=1
                else:orphan_citations.append({"case":case_name,"citation":citation})
            case_results.append({"case":case_name,"success":valid,"risk_exact":risk==gold_risk,
                "expected_risk":sorted(gold_risk),"observed_risk":sorted(risk),
                "conflict_exact":conflict==gold_conflict,"expected_conflicts":sorted(gold_conflict),
                "observed_conflicts":sorted(conflict),"escalation_expected":escalation_expected,
                "escalation_observed":escalation_actual,"financial_mismatches":f_errors,
                "elapsed_ms":round(elapsed*1000,2),"execution_mode":state["execution_mode"],
                "model_tokens":state["total_tokens"]})
        except Exception as exc:
            case_results.append({"case":case_name,"success":False,"error":type(exc).__name__+": "+str(exc)[:250]})

    if args.groq:
        if not real_key:
            live_results.append({"status":"not_run", "reason":"GROQ_API_KEY absent"})
        else:
            os.environ["GROQ_API_KEY"]=real_key
            for name,spec in CASES[:max(1,min(args.max_live,8))]:
                p,c,f,claims=make_case(spec)
                try:
                    st=run_workflow(p,c,f,use_llm=True,due_diligence=True,evidence_claims=claims)
                    live_results.append({"case":name,"mode":st["execution_mode"],
                        "tokens":st["total_tokens"],"model_errors":[e["model_error"] for e in st["events"] if e["model_error"]],
                        "risk_matches_rules_only":set(st["risk_analysis"]["risk_codes"])==set(next(x["observed_risk"] for x in case_results if x["case"]==name)),
                        "recommendation":st["report"]["recommendation"]})
                except Exception as exc:
                    live_results.append({"case":name,"error":type(exc).__name__+": "+str(exc)[:160]})

    n=len(CASES)
    report={"benchmark":"AlderPeak policy-conformance synthetic screening evaluation",
            "date_utc":datetime.now(timezone.utc).isoformat(),
            "methodology":"Independent float-formula oracle and separately coded published risk/evidence policies, evaluated against the local Python workflow. Forty variations of one synthetic sample property; labels are policy-based, not independent expert judgments.",
            "limitations":["Forty cases are controlled variations of one fictional property; risk/conflict labels were derived from the same published business thresholds, so the measured F1 reflects policy conformance, not predictive accuracy or independent expert judgments.",
                "Evidence support checks only whether cited IDs resolve to supplied synthetic records or named deterministic tools; it does not authenticate their factual correctness.",
                "Offline cases exercise Python workflow, not API, frontend, or live Groq reasoning. Optional live mode is a small smoke test only.",
                "No longitudinal prediction, real market performance, actual investment returns or inter-rater validation measured."],
            "sample_size":n,
            "metrics":{"core_workflow_task_success":{"count":success,"total":n,"rate":round(success/n,4)},
                "risk_detection":f1_stats(risk_counts),"risk_exact_case_accuracy":round(exact_risk/n,4),
                "conflict_detection":f1_stats(conflict_counts),"conflict_exact_case_accuracy":round(exact_conflict/n,4),
                "escalation":f1_stats(escalation_counts),
                "unsafe_non_escalations":escalation_counts["fn"],
                "financial_accuracy":{"checked_values":finan_samples,
                    "per_field_mean_absolute_error":{k:round(sum(errs)/len(errs),6) for k,errs in sorted(errors_by_metric.items())},
                    "out_of_tolerance":sum(len(c.get("financial_mismatches",{})) for c in case_results)},
                "evidence_id_resolvability":{"resolved":citation_good,"references":citation_total,
                    "rate":round(citation_good/citation_total,4) if citation_total else None,"orphan_ids":orphan_citations},
                "median_in_process_python_workflow_ms":round(median([c["elapsed_ms"] for c in case_results if "elapsed_ms" in c]),2)},
            "live_groq":live_results,"cases":case_results}
    out=ROOT/args.output
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"benchmark":report["benchmark"],"sample_size":n,"metrics":report["metrics"],"live_groq":live_results,"report_file":str(out)}, indent=2))
    fails=[c for c in case_results if not c.get("success") or not c.get("risk_exact") or not c.get("conflict_exact") or c.get("financial_mismatches")]
    if fails:print('REVIEW_CASES:',json.dumps(fails,indent=2)[:10000]);return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
