<div align="center">

# AlderPeak

### AI-Powered Residential Investment Intelligence

**Single Groq Investment Analyst · Evidence-Backed Screening · Deterministic Underwriting · Human-Reviewed Reports**

A full-stack application for evaluating residential rental acquisitions. AlderPeak combines property data, comparable rental evidence, financial modeling, risk checks, report generation, and human review in one investment analyst workspace.

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![Groq](https://img.shields.io/badge/Groq-Single_LLM-F97316)
![Next.js](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-ORM-B1322C)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Supported-4169E1?logo=postgresql&logoColor=white)
![AWS](https://img.shields.io/badge/AWS-Integration_%26_Deployment_Assets-232F3E?logo=amazonwebservices&logoColor=white)

**[Product](#product-experience) · [Capabilities](#key-capabilities) · [Architecture](#system-architecture) · [Setup](#run-locally-without-docker) · [Evaluation](#engineering--verification)**

</div>

## The problem

A residential investment opportunity can appear profitable when the assumed rent is high, even when comparable properties support a much lower figure. Reviewing listings, rental comparisons, financing assumptions, repair estimates, and financial spreadsheets separately makes these discrepancies easy to miss.

**AlderPeak connects the evidence to the numbers.** Analysts can challenge acquisition assumptions, compare scenarios, identify material risks, and produce a documented screening report for a human decision-maker.

## Product experience

### Acquisition overview

![AlderPeak acquisition overview](docs/screenshots/acquisition-overview.png)

The workspace includes **Acquisition Overview**, **Underwriting**, **Market Evidence**, **Investment Reports & Review**, and **Analysis Audit Trail**.

<details>
<summary><strong>Investment reports and human review</strong></summary>

![AlderPeak reports and review](docs/screenshots/investment-reports.png)

</details>

<details>
<summary><strong>Analysis audit trail</strong></summary>

![AlderPeak audit trail](docs/screenshots/analysis-audit-trail.png)

</details>

## Key capabilities

| Investment analysis | Engineering and review |
| --- | --- |
| Validated property details and editable underwriting assumptions | One Groq-powered analyst for bounded planning and grounded explanations |
| Rental comparables, supported-rent comparisons, and rent-premium flags | Mandatory Python property, market, financial, and risk checks |
| NOI, cap rate, annual cash flow, cash-on-cash return, and DSCR | Structured validation, source IDs, and evidence-consistency rules |
| Downside scenarios and transparent screening scores | SQLite/PostgreSQL persistence, report history, and execution events |
| Side-by-side rental and cash-flow scenarios | Human review decisions, PDF export, and S3 archive adapter |

## System architecture

![AlderPeak complete architecture — single-LLM application and AWS deployment configuration](docs/architecture/alderpeak-system-architecture.png)

AlderPeak uses **one LLM identity**, the *Investment Analyst*, with deterministic business services. The backend implements a **bounded Python screening workflow**: Groq can recommend whether property or market evidence should be reviewed first and can summarize the verified findings, while Python executes every required tool and controls the report's status.

**Execution flow**

1. **Property and rental evidence:** Validate listing fields and select comparable-rent evidence.
2. **Deterministic underwriting:** Calculate NOI, cap rate, DSCR, debt service, and cash flow with Python.
3. **Risk and evidence checks:** Detect unsupported rent assumptions, scenario downside, and conflicting evidence.
4. **Report verification:** Assemble an evidence-linked draft and preserve execution details.
5. **Human review:** Record the analyst's disposition and export a PDF investment screening report.

The Python-controlled workflow uses the same mandatory calculation and validation services in AI-assisted and rules-only modes.

### AWS integration and deployment configuration

The repository includes a container-based AWS deployment design connected to the application and its services:

| Component | Code and integration |
| --- | --- |
| **GitHub Actions** | Backend tests, PostgreSQL CI service, frontend build, and container build checks; a separate manual ECR publishing workflow |
| **Amazon ECR** | Container image publishing through GitHub OIDC-based AWS credentials |
| **Amazon ECS Fargate** | Backend and frontend task-definition assets in `deploy/aws/` |
| **PostgreSQL / Amazon RDS** | SQLAlchemy database configuration through `DATABASE_URL`; SQLite is used for the quick local setup |
| **Amazon S3** | `boto3` archive adapter for PDF reports and evidence records, activated through storage configuration |
| **AWS Secrets Manager + IAM** | ECS task secret references and scoped access/publishing policies |
| **Amazon CloudWatch** | `awslogs` task configuration and structured application logging |


## Run locally without Docker

**Requirements:** Python 3.11 / Conda and Node.js. The local database uses SQLite.

### Backend

From the repository root in Windows CMD or Anaconda Prompt:

```bat
conda activate docmind_env
python -m pip install -r backend\requirements.txt
if not exist .env copy .env.example .env
set PYTHONPATH=backend
python -m alembic -c backend\alembic.ini upgrade head
python -m app.db.seed
python -m uvicorn app.main:app --app-dir backend --reload
```

The backend API documentation is at **http://127.0.0.1:8000/docs**. For Groq-assisted runs, configure `GROQ_API_KEY` and `GROQ_MODEL` in the private `.env` file. The deterministic screening path works without an API key.

### Frontend

Open a second terminal:

```bat
cd frontend
npm install
npm run dev
```

Open the workspace at **http://localhost:3000**.

This standalone project initializes its own SQLite database and Alembic revision history. Keep any earlier project databases separate.

## Example: a $320,000 Dallas rental

The included **synthetic** property `DFW-001` has an illustrative asking price of **$320,000**, a listing rent of **$2,400/month**, and four rental comparables with a **$2,400/month median**.

Change the underwriting rent to **$3,500/month** and run the screening. The analysis flags an unsupported rent premium, a listing-versus-underwriting discrepancy, and a negative downside cash-flow scenario. It also compares cash flow under the $3,500 assumption with a $2,400 comparable-supported scenario and requests human verification of the conflict.

**[Open the sample PDF investment report](docs/sample-investment-report.pdf)**

The property and rental evidence are fictional portfolio test data, not live market observations. AlderPeak is a screening and decision-support application, not an automated investment decision-maker.


## Demo Videos

Explore AlderPeak's investment screening workflow, AI engineering architecture, and evaluation results.

| Demo | Technical Focus | Watch |
|---|---|---|
| **01 — Full-Stack Investment Screening** | Next.js, FastAPI, financial underwriting, market evidence, investment reporting | [Watch Demo](VIDEO_1_URL) |
| **02 — Single-LLM Analyst & Evidence Validation** | Groq LLM, Python tools, risk detection, evidence checks, human review, audit trail | [Watch Demo](VIDEO_2_URL) |
| **03 — AI System Evaluation & Benchmarking** | Financial accuracy, precision, recall, F1-score, workflow reliability, 40-case evaluation, live Groq testing | [Watch Demo](VIDEO_3_URL) |


## Evaluation & Verification

AlderPeak was evaluated across **40 synthetic residential investment-screening scenarios**, measuring financial correctness, risk identification, evidence consistency, human-review escalation, and workflow reliability.

### Evaluation Results

| Evaluation Metric | Result |
|---|---:|
| Workflow Task Success Rate | **100% (40/40)** |
| Risk Detection Precision | **1.00** |
| Risk Detection Recall | **1.00** |
| Risk Detection F1-Score | **1.00** |
| Exact Risk-Set Accuracy | **100%** |
| Evidence Conflict Detection Precision | **1.00** |
| Evidence Conflict Detection Recall | **1.00** |
| Evidence Conflict Detection F1-Score | **1.00** |
| Human Escalation Recall | **100%** |
| Unsafe Non-Escalations | **0** |
| Financial Calculations Within Tolerance | **399/399** |
| Evidence Reference Resolvability | **100% (428/428)** |
| Median Python Workflow Latency | **0.24 ms** |

### Live LLM Evaluation

Three investment-screening scenarios were executed using **Groq**, validating LLM execution reliability and consistency with the deterministic risk-analysis baseline.

| Test Scenario | Tokens Used | Risk Agreement | Model Errors |
|---|---:|---|---|
| Baseline Market Rent | 1,079 | Pass | 0 |
| Unsupported Rent Premium | 1,120 | Pass | 0 |
| Rent Premium Boundary | 1,098 | Pass | 0 |
| **Overall** | **1,099 avg.** | **3/3 passed** | **0** |

### Evaluation Methodology

- **Financial correctness:** Validated NOI, cap rate, DSCR, cash flow, and cash-on-cash return against expected numerical outputs.
- **Risk detection:** Measured precision, recall, F1-score, and exact-case accuracy using predefined risk labels.
- **Evidence reliability:** Evaluated conflict detection and source-reference resolvability.
- **Decision safety:** Measured human-escalation recall and unsafe non-escalations.
- **Workflow reliability:** Verified successful completion of screening scenarios and consistency of LLM-assisted outputs.
- **Execution efficiency:** Recorded in-process Python execution time and live LLM token usage.

Evaluations used controlled synthetic scenarios and predefined financial and risk policies. Results measure policy conformance and workflow behavior within the tested conditions, rather than independently validated real-world investment outcomes.

**Reproduce the evaluation:**

```bash
# Run synthetic policy-conformance evaluation
python evals/run_portfolio_evaluation.py

# Run evaluation with three live Groq scenarios
python evals/run_portfolio_evaluation.py --groq --max-live 3
```


## Repository structure

```text
AlderPeak-Investment-Intelligence/
├── backend/                # FastAPI, one AI analyst, deterministic tools, tests, migrations
├── frontend/               # Next.js investment workspace and live analysis history
├── data/synthetic/         # Fictional property and comparable datasets
├── docs/
│   ├── architecture/       # One combined architecture PNG and editable PowerPoint
│   ├── screenshots/        # Application screenshots
│   └── sample-investment-report.pdf
├── deploy/aws/             # ECS task definitions and IAM policies
├── scripts/                # Report archive utility
├── .github/workflows/      # CI and ECR publishing workflows
├── .env.example            # Local configuration template
├── docker-compose.yml     # Optional containerized execution
├── environment.yml        # Conda environment
└── README.md               # Project documentation
```
