"""Local no-key single-analyst end-to-end check: python -m app.graph.smoke --rent 3500"""
import argparse
import json
from pathlib import Path
from app.graph.workflow import run_workflow

ROOT = Path(__file__).resolve().parents[3]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--rent', type=float, default=3500.0)
    parser.add_argument('--groq', action='store_true', help='Use GROQ_API_KEY if configured')
    args = parser.parse_args()
    prop = json.loads((ROOT/'data/synthetic/property_dallas_demo.json').read_text())
    comps = json.loads((ROOT/'data/synthetic/rental_comparables.json').read_text())
    inputs = {**prop['financial_inputs'], 'monthly_rent': args.rent}
    result = run_workflow(prop, comps, inputs, use_llm=args.groq)
    report = result['report']
    print(json.dumps({
        'mode': result['execution_mode'], 'tokens': result['total_tokens'],
        'trace_agents': [e['agent'] for e in result['events']],
        'rent_assumption': args.rent,
        'comparable_median': report['market']['rent_median'],
        'risk_codes': report['risk']['risk_codes'],
        'cash_flow': report['financial']['annual_cash_flow'],
        'deal_score': report['score']['score'],
        'status': report['status'],
    }, indent=2))

if __name__ == '__main__':
    main()
