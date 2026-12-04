"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Activity, AlertCircle, ArrowRight, Building2, Calculator, CheckCircle2, ChevronDown, Save, History, FileText, Home, Layers3, MapPin, ShieldCheck, SlidersHorizontal, Play, ShieldAlert, ChevronRight, Download, UserCheck } from "lucide-react";
import { comparableRentSummary, validRentAmount } from "../lib/comparable-rent";

type FieldName =
  | "purchase_price" | "monthly_rent" | "other_monthly_income" | "vacancy_pct"
  | "annual_property_tax" | "annual_insurance" | "annual_maintenance"
  | "property_management_pct" | "monthly_hoa" | "monthly_owner_utilities"
  | "annual_other_operating_expenses" | "annual_capex_reserve"
  | "down_payment_pct" | "annual_interest_rate_pct" | "loan_term_years"
  | "closing_costs" | "upfront_renovation" | "initial_cash_reserve";
type FinancialInputs = Record<FieldName, number>;
type FinancialMetrics = {
  potential_annual_rent: number;
  vacancy_loss: number;
  effective_gross_income: number;
  property_management_expense: number;
  total_operating_expenses: number;
  net_operating_income: number;
  cap_rate_pct: number;
  loan_amount: number;
  monthly_debt_service: number;
  annual_debt_service: number;
  annual_capex_reserve: number;
  annual_cash_flow: number;
  monthly_cash_flow: number;
  initial_cash_invested: number;
  cash_on_cash_pct: number | null;
  dscr: number | null;
  warning_codes: string[];
};
type AnalysisSummary = {
  id: string; property_id: string; status: string; created_at: string;
  annual_cash_flow: number; cap_rate_pct: number; warning_codes: string[];
};
type StoredAnalysis = {
  id: string; financial_inputs: Record<FieldName, string>; financial_metrics: FinancialMetrics;
  input_warnings: string[];
};
type Comparable = {
  id: string; location: string; bedrooms: number; bathrooms: number;
  interior_sqft: number; monthly_rent: number | string; record_type?: string;
};

type AgentTrace = {
  sequence: number; agent: string; action: string; elapsed_ms: number;
  llm_used: boolean; tokens: number; model_error: string | null; details: Record<string, unknown>;
};
type RiskFinding = { code: string; severity: string; message: string; evidence_ids: string[] };
type EvidenceConflict = {code:string;severity:string;message:string;evidence_ids:string[];review_area:string;status:string};
type EvidenceScenario = {label:string;monthly_rent:number;upfront_renovation:number;annual_cash_flow:number;cash_on_cash_pct:number|null};
type EvidenceReview = {
  status:string;human_escalation_required:boolean;conflicts:EvidenceConflict[];
  scenarios:EvidenceScenario[];requested_review_areas:string[];
  rechecks:Record<string,{status:string;note:string}>;review_instructions:string;source_notice:string;
};
type AgentReport = {
  due_diligence?: EvidenceReview | null;
  status: string; recommendation: string; summary: string;
  market: {comparable_count:number;rent_min:number|null;rent_median:number|null;rent_max:number|null;rent_premium_pct:number|null;comparable_ids:string[];warnings:string[];commentary:string};
  risk: {findings:RiskFinding[];downside_scenario:{annual_cash_flow:number;monthly_rent:number;vacancy_pct:number}};
  score: {score:number|null;status:string;weights:Record<string,number>;subscores:Record<string,number>};
  evidence_ids: string[]; limitations: string[];
};
type AgentRun = {
  id: string; analysis_id: string; status:string; execution_mode:string;total_tokens:number;
  report: AgentReport | null;events:AgentTrace[];created_at:string;error_code:string|null;review_status:string;
};

type ReportHistory = {
  execution_id:string; property_id:string; analysis_id:string;
  created_at:string; status:string; review_status:string;
  report_score:number|null; execution_mode:string; report_version:number;
};
type RentScenario = {
  label: string; monthly_rent: number; financial_metrics: FinancialMetrics;
  deal_score: number | null; score_status: string;
  risk_findings: RiskFinding[]; downside_cash_flow: number;
};
type RentComparison = {
  status: "complete" | "insufficient_evidence";
  reference_type: string; source_notice: string;
  comparable_ids: string[]; comparable_count: number;
  analyst: RentScenario; comparable_median: RentScenario | null;
  delta: { monthly_rent: number; annual_cash_flow: number; deal_score: number | null } | null;
  reason: string | null;
};
type ReviewDecision = "approved" | "rejected" | "revision_requested";
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const defaultInputs: FinancialInputs = {
  purchase_price: 320000, monthly_rent: 2400, other_monthly_income: 0,
  vacancy_pct: 5, annual_property_tax: 6400, annual_insurance: 2100,
  annual_maintenance: 2400, property_management_pct: 8, monthly_hoa: 0,
  monthly_owner_utilities: 0, annual_other_operating_expenses: 0,
  annual_capex_reserve: 1800, down_payment_pct: 25,
  annual_interest_rate_pct: 6.75, loan_term_years: 30,
  closing_costs: 9000, upfront_renovation: 5000, initial_cash_reserve: 0,
};
const inputSignature = (input: FinancialInputs) => JSON.stringify(
  (Object.keys(defaultInputs) as FieldName[]).map(key => [key, input[key]])
);

const fieldGroups: { title: string; subtitle: string; fields: [FieldName, string, string][] }[] = [
  { title: "Property income", subtitle: "Year-one rental assumptions", fields: [
    ["purchase_price", "Asking price", "$"], ["monthly_rent", "Monthly rental income", "$"],
    ["other_monthly_income", "Other monthly income", "$"], ["vacancy_pct", "Vacancy / collection loss", "%"],
  ]},
  { title: "Operating expenses", subtitle: "Recurring costs used to calculate NOI", fields: [
    ["annual_property_tax", "Annual property tax", "$"], ["annual_insurance", "Annual insurance", "$"],
    ["annual_maintenance", "Annual maintenance", "$"], ["property_management_pct", "Property management fee", "%"],
    ["monthly_hoa", "Monthly HOA", "$"], ["monthly_owner_utilities", "Monthly owner utilities", "$"],
    ["annual_other_operating_expenses", "Other annual expenses", "$"], ["annual_capex_reserve", "Annual capital reserve", "$"],
  ]},
  { title: "Financing & upfront costs", subtitle: "Conventional fixed-rate mortgage example", fields: [
    ["down_payment_pct", "Down payment", "%"], ["annual_interest_rate_pct", "Annual interest rate", "%"],
    ["loan_term_years", "Loan term (years)", "yr"], ["closing_costs", "Closing costs", "$"],
    ["upfront_renovation", "Upfront improvements", "$"], ["initial_cash_reserve", "Initial cash reserve", "$"],
  ]},
];

const usd = (value: number) => new Intl.NumberFormat("en-US", {
  style: "currency", currency: "USD", minimumFractionDigits: 0, maximumFractionDigits: 0,
}).format(value);
const percent = (value: number | null) => value === null ? "N/A" : `${value.toFixed(2)}%`;
const displayRent = (value: number | string) => {
  const rent = validRentAmount(value);
  return rent === null ? "Unavailable" : usd(rent);
};
const reportReviewLabel = (status: string) => {
  switch (status) {
    case "approved": return "Report approved";
    case "rejected": return "Report rejected";
    case "revision_requested": return "Revisions requested";
    case "pending_human_review": return "Awaiting report review";
    default: return status.replaceAll("_", " ");
  }
};

export default function HomePage() {
  const [values, setValues] = useState<FinancialInputs>(defaultInputs);
  // The preview is always tied to the exact input snapshot used for its calculation.
  // Outdated responses can never appear next to newly edited assumptions.
  const [preview, setPreview] = useState<{ signature: string; metrics: FinancialMetrics } | null>(null);
  const latestPreviewRequest = useRef(0);
  const previewInFlight = useRef<{ signature: string; controller: AbortController } | null>(null);
  const lastSuccessfulPreview = useRef<string | null>(null);
  const inputVersion = useRef(0);
  const userEdited = useRef(false);
  const agentRunRequested = useRef(false);
  const results = preview?.signature === inputSignature(values) ? preview.metrics : null;
  const [comparables, setComparables] = useState<Comparable[]>([]);
  const [calculating, setCalculating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savedAnalyses, setSavedAnalyses] = useState<AnalysisSummary[]>([]);
  const [historyAvailable, setHistoryAvailable] = useState(false);
  const [agentRun, setAgentRun] = useState<AgentRun | null>(null);
  const [dueDiligenceEnabled, setDueDiligenceEnabled] = useState(true);
  const [leaseRentClaim, setLeaseRentClaim] = useState("");
  const [repairCostClaim, setRepairCostClaim] = useState("");
  const [agentBusy, setAgentBusy] = useState(false);
  const [agentError, setAgentError] = useState<string | null>(null);
  const [useGroq] = useState(true);
  const [activeView, setActiveView] = useState<"overview" | "underwriting" | "market" | "reports" | "activity">("overview");
  const [reportHistory, setReportHistory] = useState<ReportHistory[]>([]);
  const [historicalReport, setHistoricalReport] = useState(false);
  const [reviewer, setReviewer] = useState("");
  const [reviewDecision, setReviewDecision] = useState<ReviewDecision>("approved");
  const [reviewNotes, setReviewNotes] = useState("");
  const [reviewBusy, setReviewBusy] = useState(false);
  const [reviewMessage, setReviewMessage] = useState<string | null>(null);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [archiveBusy, setArchiveBusy] = useState(false);
  const [archiveMessage, setArchiveMessage] = useState<{id: string; status: string; text: string} | null>(null);
  const [comparison, setComparison] = useState<{ signature: string; data: RentComparison } | null>(null);
  const [comparisonBusy, setComparisonBusy] = useState(false);
  const [comparisonError, setComparisonError] = useState<string | null>(null);
  const comparisonRequest = useRef(0);
  const comparisonController = useRef<AbortController | null>(null);
  const activeComparison = comparison?.signature === inputSignature(values) ? comparison.data : null;


  const calculate = useCallback(async (inputs: FinancialInputs) => {
    const signature = inputSignature(inputs);
    if (previewInFlight.current?.signature === signature) return;
    const requestId = ++latestPreviewRequest.current;
    previewInFlight.current?.controller.abort();
    const controller = new AbortController();
    previewInFlight.current = { signature, controller };
    setCalculating(true);
    setError(null);
    try {
      const response = await fetch(`${API_URL}/api/v1/financials/preview`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(inputs), signal: controller.signal,
      });
      if (!response.ok) throw new Error(`Preview request failed (HTTP ${response.status}). Check the inputs and API server.`);
      const metrics = (await response.json()) as FinancialMetrics;
      if (requestId === latestPreviewRequest.current && !controller.signal.aborted) {
        setPreview({ signature, metrics });
        lastSuccessfulPreview.current = signature;
      }
    } catch (e) {
      if (requestId === latestPreviewRequest.current && !controller.signal.aborted) {
        setError(e instanceof Error ? e.message : "Unable to connect to the API.");
      }
    } finally {
      if (requestId === latestPreviewRequest.current) {
        previewInFlight.current = null;
        setCalculating(false);
      }
    }
  }, []);

  // Debounce edits so fast typing doesn't fire one API request per keystroke.
  // The manual Recalculate button remains available for immediate retries.
  useEffect(() => {
    const signature = inputSignature(values);
    if (signature === lastSuccessfulPreview.current) return;
    const timer = setTimeout(() => { void calculate(values); }, 450);
    return () => clearTimeout(timer);
  }, [values, calculate]);

  const refreshSaved = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/api/v1/properties/DFW-001/analyses`);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const rows = (await response.json()) as AnalysisSummary[];
      setSavedAnalyses(rows);
      setHistoryAvailable(true);
    } catch {
      setHistoryAvailable(false);
    }
  }, []);

  // Read-only scenario comparison: does not change inputs, agent reports or stored records.
  const compareRentScenarios = async () => {
    const submittedInputs = { ...values };
    const signature = inputSignature(submittedInputs);
    const requestId = ++comparisonRequest.current;
    comparisonController.current?.abort();
    const controller = new AbortController();
    comparisonController.current = controller;
    setComparisonBusy(true);
    setComparisonError(null);
    setComparison(null);
    try {
      const response = await fetch(`${API_URL}/api/v1/properties/DFW-001/rent-scenarios`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(submittedInputs), signal: controller.signal,
      });
      if (!response.ok) throw new Error(`Scenario comparison failed (HTTP ${response.status}). Confirm the local database and API are running.`);
      const data = (await response.json()) as RentComparison;
      if (comparisonRequest.current === requestId && !controller.signal.aborted) {
        setComparison({ signature, data });
      }
    } catch (e) {
      if (comparisonRequest.current === requestId && !controller.signal.aborted) {
        setComparisonError(e instanceof Error ? e.message : "Scenario comparison is unavailable.");
      }
    } finally {
      if (comparisonRequest.current === requestId) {
        comparisonController.current = null;
        setComparisonBusy(false);
      }
    }
  };

  const saveAnalysis = async () => {
    const submittedInputs = { ...values };
    const submittedVersion = inputVersion.current;
    setSaving(true);
    setSaveError(null);
    setSaveNotice(null);
    try {
      const response = await fetch(`${API_URL}/api/v1/properties/DFW-001/analyses`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ financial_inputs: submittedInputs }),
      });
      if (!response.ok) {
        if (response.status === 503) throw new Error("Saved records are temporarily unavailable. Please contact your administrator.");
        if (response.status === 404) throw new Error("This property record is unavailable. Please contact your administrator.");
        throw new Error(`Unable to save analysis (HTTP ${response.status}). Check inputs and the API.`);
      }
      const record = (await response.json()) as StoredAnalysis;
      if (inputVersion.current === submittedVersion) {
        const signature = inputSignature(submittedInputs);
        setPreview({ signature, metrics: record.financial_metrics });
        lastSuccessfulPreview.current = signature;
      }
      setSaveNotice(`Saved immutable financial snapshot ${record.id.slice(0, 8)}.`);
      if (record.input_warnings.length) {
        setSaveNotice(`Saved snapshot ${record.id.slice(0, 8)} with ${record.input_warnings.length} assumption warning(s).`);
      }
      await refreshSaved();
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : "Could not save analysis.");
    } finally {
      setSaving(false);
    }
  };

  const refreshReportHistory = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/api/v1/properties/DFW-001/reports`);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      setReportHistory((await response.json()) as ReportHistory[]);
    } catch { /* History may be unavailable on older API versions. */ }
  }, []);

  const openHistoricalReport = async (executionId: string) => {
    setAgentError(null);
    setReviewError(null);
    setReviewMessage(null);
    try {
      const response = await fetch(`${API_URL}/api/v1/agent-analyses/${executionId}`);
      if (!response.ok) throw new Error(`Unable to load report (HTTP ${response.status}).`);
      const data = (await response.json()) as AgentRun;
      if (!data.report) throw new Error("This execution does not have a completed report.");
      setAgentRun(data);
      setHistoricalReport(true);
    } catch (err) {
      setAgentError(err instanceof Error ? err.message : "Could not load report.");
    }
  };

  const submitReview = async () => {
    if (!agentRun?.report || !reviewer.trim()) return;
    setReviewBusy(true);
    setReviewError(null);
    setReviewMessage(null);
    try {
      const response = await fetch(`${API_URL}/api/v1/agent-analyses/${agentRun.id}/reviews`, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({decision: reviewDecision, reviewer: reviewer.trim(), notes: reviewNotes.trim()}),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        const detail = typeof body.detail === "string" ? body.detail : `Review failed (HTTP ${response.status}).`;
        throw new Error(detail);
      }
      setAgentRun(prev => prev ? {...prev, review_status: reviewDecision} : prev);
      setReviewMessage(`Review decision recorded: ${reportReviewLabel(reviewDecision)}. This is not property-purchase approval.`);
      await refreshReportHistory();
    } catch (err) {
      setReviewError(err instanceof Error ? err.message : "Review not saved.");
    } finally {
      setReviewBusy(false);
    }
  };

  const archiveReport = async () => {
    if (!agentRun?.report || archiveBusy) return;
    const id = agentRun.id;
    const status = agentRun.review_status;
    if (!window.confirm("Archive this report and supporting evidence to the configured document storage? Only use fictional reviewer details for this sample.")) return;
    setArchiveBusy(true);
    setArchiveMessage(null);
    try {
      const response = await fetch(`${API_URL}/api/v1/agent-analyses/${id}/archive`, {method: "POST"});
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : `Archive failed (HTTP ${response.status}).`);
      setArchiveMessage({id, status, text: `Archived PDF and evidence to private S3: ${body.pdf_key}`});
    } catch (err) {
      setArchiveMessage({id, status, text: err instanceof Error ? err.message : "Archive unavailable."});
    } finally { setArchiveBusy(false); }
  };

  const runAgentAnalysis = async () => {
    agentRunRequested.current = true;
    const submittedInputs = { ...values };
    const submittedVersion = inputVersion.current;
    setAgentRun(null);
    setHistoricalReport(false);
    setReviewMessage(null);
    setReviewError(null);
    setAgentBusy(true);
    setAgentError(null);
    try {
      const response = await fetch(`${API_URL}/api/v1/properties/DFW-001/agent-analyses`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          financial_inputs: submittedInputs, use_llm: useGroq,
          due_diligence: dueDiligenceEnabled,
          evidence_claims: dueDiligenceEnabled ? [
            ...(Number(leaseRentClaim) > 0 && Number.isFinite(Number(leaseRentClaim)) ? [{
              source_id: "DEMO-LEASE-CLAIM", kind: "lease_monthly_rent",
              amount: Number(leaseRentClaim), source_label: "Synthetic user-entered lease claim (not authenticated)",
            }] : []),
            ...(Number(repairCostClaim) > 0 && Number.isFinite(Number(repairCostClaim)) ? [{
              source_id: "DEMO-INSPECTION-CLAIM", kind: "inspection_repair_cost",
              amount: Number(repairCostClaim), source_label: "Synthetic user-entered inspection estimate (not verified)",
            }] : []),
          ] : [],
        }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || `Investment analysis failed (HTTP ${response.status}).`);
      }
      const record = (await response.json()) as AgentRun;
      if (inputVersion.current === submittedVersion) {
        setAgentRun(record);
        setHistoricalReport(false);
      } else {
        setAgentError("The analysis completed for previous inputs. Run again to review the edited assumptions.");
      }
      await refreshSaved();
      await refreshReportHistory();
    } catch (e) {
      setAgentError(e instanceof Error ? e.message : "Investment analysis failed.");
    } finally {
      setAgentBusy(false);
    }
  };

  const restoreAnalysis = async (runId: string) => {
    setSaveError(null);
    try {
      const response = await fetch(`${API_URL}/api/v1/analyses/${runId}`);
      if (!response.ok) throw new Error(`Unable to load saved analysis (HTTP ${response.status}).`);
      const record = (await response.json()) as StoredAnalysis;
      const restored = Object.fromEntries(
        (Object.keys(defaultInputs) as FieldName[]).map(key => [key, Number(record.financial_inputs[key])])
      ) as FinancialInputs;
      inputVersion.current += 1;
      userEdited.current = true;
      previewInFlight.current?.controller.abort();
      previewInFlight.current = null;
      latestPreviewRequest.current += 1;
      setCalculating(false);
      setAgentRun(null);
      setHistoricalReport(false);
      setAgentError(null);
      comparisonController.current?.abort();
      comparisonRequest.current += 1;
      setComparisonBusy(false);
      setComparison(null);
      setComparisonError(null);
      setValues(restored);
      const signature = inputSignature(restored);
      setPreview({ signature, metrics: record.financial_metrics });
      lastSuccessfulPreview.current = signature;
      setError(null);
      setSaveNotice(`Viewing saved snapshot ${record.id.slice(0, 8)}. New edits are not saved automatically.`);
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : "Unable to restore saved inputs.");
    }
  };

  useEffect(() => {
    // Synthetic sample data only. The preview works without this fetch using built-in defaults.
    const load = async () => {
      let demoInputs: FinancialInputs = defaultInputs;
      try {
        const response = await fetch(`${API_URL}/api/v1/demo-case`);
        if (!response.ok) throw new Error(`Demo case unavailable (HTTP ${response.status})`);
        const data = await response.json();
        const loaded = data?.property?.financial_inputs as FinancialInputs | undefined;
        if (loaded) {
          demoInputs = loaded;
          if (!userEdited.current) setValues(loaded);
        }
        if (Array.isArray(data?.comparables)) setComparables(data.comparables);
        try {
          const dbComps = await fetch(`${API_URL}/api/v1/properties/DFW-001/comparables`);
          if (dbComps.ok) setComparables((await dbComps.json()) as Comparable[]);
        } catch { /* Keep explicitly synthetic bundled evidence if DB is not running. */ }
      } catch {
        // Automatic preview refresh uses the bundled defaults if demo data is offline.
      }
      await loadLastAgentRun(demoInputs);
    };
    const loadLastAgentRun = async (expectedInputs: FinancialInputs) => {
      try {
        const response = await fetch(`${API_URL}/api/v1/properties/DFW-001/agent-analyses`);
        if (response.ok) {
          const records = (await response.json()) as AgentRun[];
          if (records.length && records[0].status === "completed") {
            const saved = await fetch(`${API_URL}/api/v1/analyses/${records[0].analysis_id}`);
            if (!saved.ok) return;
            const analysis = (await saved.json()) as StoredAnalysis;
            const inputs = Object.fromEntries((Object.keys(defaultInputs) as FieldName[])
              .map(key => [key, Number(analysis.financial_inputs[key])])) as FinancialInputs;
            // Only restore an agent report when it belongs to these same form inputs.
            if (!userEdited.current && !agentRunRequested.current && inputSignature(inputs) === inputSignature(expectedInputs)) {
              setAgentRun(records[0]);
            }
          }
        }
      } catch { /* Core property data works without analysis history. */ }
    };
    void load();
    void refreshSaved();
    void refreshReportHistory();
  }, [refreshSaved, refreshReportHistory]);

  const changeValue = (key: FieldName, nextValue: string) => {
    inputVersion.current += 1;
    userEdited.current = true;
    previewInFlight.current?.controller.abort();
    previewInFlight.current = null;
    latestPreviewRequest.current += 1;
    setCalculating(false);
    setError(null);
    setSaveNotice(null);
    setAgentError(null);
    setAgentRun(null); // Never display a stale agent report beside changed assumptions.
    comparisonController.current?.abort();
    comparisonRequest.current += 1;
    setComparisonBusy(false);
    setComparison(null);
    setComparisonError(null);
    setHistoricalReport(false);
    setReviewMessage(null);
    setValues(current => ({ ...current, [key]: nextValue === "" ? 0 : Number(nextValue) }));
  };
  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void calculate(values);
  };

  const viewTitles: Record<"overview" | "underwriting" | "market" | "reports" | "activity", string> = {
    overview: "Acquisition overview",
    underwriting: "Financial underwriting",
    market: "Market evidence",
    reports: "Investment reports",
    activity: "Analysis audit trail",
  };
  const navItems = [
    {id:"overview" as const, name:"Overview", icon: Home, detail:"01"},
    {id:"underwriting" as const, name:"Underwriting", icon: Calculator, detail:"02"},
    {id:"market" as const, name:"Market evidence", icon: Layers3, detail:"03"},
    {id:"reports" as const, name:"Reports & review", icon: FileText, detail:"04"},
    {id:"activity" as const, name:"Audit trail", icon: Activity, detail:"05"},
  ];
  // API monetary fields may be serialized Decimal strings (e.g. "2350.00").
  // Normalize before computing the median, never concatenate raw strings.
  const { median: compMedian, count: validComparableCount } = comparableRentSummary(comparables);
  const rentVariance = compMedian !== null && compMedian > 0 && Number.isFinite(values.monthly_rent)
    ? (values.monthly_rent / compMedian - 1) * 100 : null;
  const activeRiskCount = agentRun?.report?.risk.findings.length ?? 0;
  const caseStatus = agentRun ? agentRun.review_status : "ready_for_screening";
  const caseStatusLabel = caseStatus === "ready_for_screening" ? "Ready for screening" : reportReviewLabel(caseStatus);
  const runScreening = () => { setActiveView("reports"); void runAgentAnalysis(); };
  const stat = (label: string, value: string, detail: string, danger = false, highlight = false) => (
    <div className={`stat-card ${highlight ? "stat-highlight" : ""}`}>
      <div className="stat-label">{label}</div>
      <div className={`stat-value ${danger ? "negative" : ""}`}>{value}</div>
      <div className="stat-detail">{detail}</div>
    </div>
  );
  const renderMetrics = () => results ? <div className="stat-grid">
    {stat("Net operating income", usd(results.net_operating_income), "Annual · before financing")}
    {stat("Annual cash flow", usd(results.annual_cash_flow), "After debt and reserves", results.annual_cash_flow < 0, true)}
    {stat("Capitalization rate", percent(results.cap_rate_pct), "Year-one · unlevered")}
    {stat("Debt coverage", results.dscr === null ? "N/A" : `${results.dscr.toFixed(2)}×`, "NOI / annual debt service", results.dscr !== null && results.dscr < 1.2)}
  </div> : <div className="waiting-card">{calculating ? "Updating your financial model…" : error || "Calculating initial financial performance…"}</div>;
  const renderBreakdown = () => results ? <div className="finance-breakdown">
    <div className="breakdown-row-title"><span>Annual operating picture</span><small>USD / year</small></div>
    {[
      {name:"Effective gross income",value:results.effective_gross_income,kind:"income",max:results.effective_gross_income},
      {name:"Operating expenses",value:results.total_operating_expenses,kind:"operating",max:results.effective_gross_income},
      {name:"Debt service",value:results.annual_debt_service,kind:"debt",max:results.effective_gross_income},
      {name:"Capital reserve",value:results.annual_capex_reserve,kind:"reserve",max:results.effective_gross_income},
    ].map(item => <div className="bar-group" key={item.name}>
      <div className="bar-head"><span>{item.name}</span><strong>{usd(item.value)}</strong></div>
      <div className="bar-rail"><div className={`bar-segment ${item.kind}`} style={{width:`${Math.min(100, Math.max(0, item.max ? item.value / item.max * 100 : 0))}%`}} /></div>
    </div>)}
    <div className="breakdown-bottom"><span>Initial equity & upfront capital</span><strong>{usd(results.initial_cash_invested)}</strong></div>
    <div className="breakdown-bottom"><span>Cash-on-cash return</span><strong className={results.cash_on_cash_pct !== null && results.cash_on_cash_pct < 0 ? "negative" : ""}>{percent(results.cash_on_cash_pct)}</strong></div>
  </div> : null;
  const renderComparableTable = () => <div className="table-scroll"><table className="data-table">
    <thead><tr><th>Reference</th><th>Property type</th><th>Size</th><th>Monthly rent</th><th>Source</th></tr></thead>
    <tbody>{comparables.length ? comparables.map(comp => <tr key={comp.id}>
      <td><span className="ref-name">{comp.id}</span></td><td>{comp.bedrooms} bed · {comp.bathrooms} bath</td><td>{comp.interior_sqft.toLocaleString()} sq ft</td><td className="strong-cell">{displayRent(comp.monthly_rent)}</td><td><span className="source-label">Synthetic record</span></td>
    </tr>) : <tr><td colSpan={5}>Comparable records are unavailable. Check the data connection.</td></tr>}</tbody>
  </table></div>;
  const renderScenarioComparison = () => <div className="section-card comparison-card">
    <div className="section-card-head"><div><span className="overline">SENSITIVITY MODEL</span><h3>Rent assumption comparison</h3><p>Compare your underwriting with the median rental comparable without changing the submitted rent.</p></div>
    <button className="outline-button" type="button" disabled={comparisonBusy || calculating || !results} onClick={() => void compareRentScenarios()}><Layers3 size={16}/>{comparisonBusy ? "Comparing…" : "Compare scenarios"}</button></div>
    {comparisonError && <div className="inline-error">{comparisonError}</div>}
    {activeComparison && <>
      <p className="source-caption">{activeComparison.source_notice}</p>
      {activeComparison.comparable_median ? <>
        <div className="table-scroll"><table className="data-table scenario-results"><thead><tr><th>Financial measure</th><th>Underwritten case</th><th>Comparable-based case</th></tr></thead><tbody>
          {[
            ["Monthly rental income",usd(activeComparison.analyst.monthly_rent),usd(activeComparison.comparable_median.monthly_rent)],
            ["Net operating income",usd(activeComparison.analyst.financial_metrics.net_operating_income),usd(activeComparison.comparable_median.financial_metrics.net_operating_income)],
            ["Annual cash flow",usd(activeComparison.analyst.financial_metrics.annual_cash_flow),usd(activeComparison.comparable_median.financial_metrics.annual_cash_flow)],
            ["Capitalization rate",percent(activeComparison.analyst.financial_metrics.cap_rate_pct),percent(activeComparison.comparable_median.financial_metrics.cap_rate_pct)],
            ["Cash-on-cash return",percent(activeComparison.analyst.financial_metrics.cash_on_cash_pct),percent(activeComparison.comparable_median.financial_metrics.cash_on_cash_pct)],
            ["Debt service coverage",activeComparison.analyst.financial_metrics.dscr?.toFixed(2) ?? "N/A",activeComparison.comparable_median.financial_metrics.dscr?.toFixed(2) ?? "N/A"],
            ["Screening score",`${activeComparison.analyst.deal_score ?? "N/A"}/100`,`${activeComparison.comparable_median.deal_score ?? "N/A"}/100`],
          ].map(([label,a,b]) => <tr key={label}><td>{label}</td><td className="strong-cell">{a}</td><td className="strong-cell">{b}</td></tr>)}
        </tbody></table></div>
        {activeComparison.delta && <div className="analysis-insight"><AlertCircle size={18}/><span><strong>{usd(Math.abs(activeComparison.delta.annual_cash_flow))}</strong> difference in annual cash flow between the two rental assumptions.</span></div>}
        <div className="risk-split"><div><strong>Underwritten scenario</strong>{activeComparison.analyst.risk_findings.length ? activeComparison.analyst.risk_findings.map(r => <p key={r.code}>{r.message}</p>) : <p>No automatic risk flags.</p>}</div>
          <div><strong>Comparable-based scenario</strong>{activeComparison.comparable_median.risk_findings.length ? activeComparison.comparable_median.risk_findings.map(r => <p key={r.code}>{r.message}</p>) : <p>No automatic risk flags.</p>}</div></div>
      </> : <div className="analysis-insight">{activeComparison.reason || "Not enough comparable evidence is available to model an alternative rental case."}</div>}
    </>}
  </div>;
  const renderReviewPanel = () => agentRun?.report ? <div className="review-card">
    <div className="review-card-title"><div><span className="overline">HUMAN REVIEW WORKFLOW</span><h3>Review and disposition</h3><p>Record an accountable decision on this screening report.</p></div><span className={`status-badge ${agentRun.review_status === "approved" ? "status-green" : ""}`}>{reportReviewLabel(agentRun.review_status)}</span></div>
    {agentRun.review_status === "pending_human_review" ? <div className="review-form">
      <label>Reviewer name<input type="text" value={reviewer} onChange={e=>setReviewer(e.target.value)} placeholder="Full name" maxLength={80}/></label>
      <label>Disposition<select value={reviewDecision} onChange={e=>setReviewDecision(e.target.value as ReviewDecision)}><option value="approved">Approve report</option><option value="revision_requested">Request revisions</option><option value="rejected">Reject report</option></select></label>
      <label className="full-span">Review comments<textarea rows={3} maxLength={2000} placeholder="Rationale, concerns, or requested follow-up…" value={reviewNotes} onChange={e=>setReviewNotes(e.target.value)}/></label>
      <button className="primary-button full-span" type="button" disabled={reviewBusy || reviewer.trim().length < 2 ||
        ((reviewDecision !== "approved" && !reviewNotes.trim()) ||
         (reviewDecision === "approved" && agentRun?.report?.due_diligence?.human_escalation_required && reviewNotes.trim().length < 20))} onClick={() => void submitReview()}><UserCheck size={17}/>{reviewBusy ? "Recording decision…" : "Record decision"}</button>
    </div> : <div className="success-line"><CheckCircle2 size={18}/> Decision recorded. A new run is required to revise this analysis.</div>}
    {agentRun.report.due_diligence?.human_escalation_required && <p className="source-caption">Unresolved evidence conflicts: approving this screening report requires a rationale of at least 20 characters. Acknowledging the report is not approval to acquire the property.</p>}
    {reviewMessage && <div className="success-line">{reviewMessage}</div>}
    {reviewError && <div className="inline-error">{reviewError}</div>}
    <div className="report-actions">
      <a className="outline-button" href={`${API_URL}/api/v1/agent-analyses/${agentRun.id}/report.pdf`} download={`AlderPeak-${agentRun.id.slice(0,8)}.pdf`}><Download size={16}/> Download PDF</a>
      <button className="text-button" type="button" disabled={archiveBusy || reviewBusy} onClick={() => void archiveReport()}><Save size={15}/>{archiveBusy ? "Archiving…" : "Archive to document storage"}</button>
    </div>
    {archiveMessage?.id === agentRun.id && <p className="source-caption">{archiveMessage.text}</p>}
    <p className="tiny-legal">Report approval is not authorization to purchase a property. Reviewer identity is entered manually in this implementation.</p>
  </div> : null;
  const renderReport = () => agentRun?.report ? <>
    <section className="section-card report-card">
      <div className="section-card-head"><div><span className="overline">SCREENING MEMORANDUM</span><h3>Investment assessment</h3><p>Analysis {agentRun.id.slice(0,8).toUpperCase()} · {new Date(agentRun.created_at).toLocaleDateString("en-US",{month:"long",day:"numeric",year:"numeric"})}</p></div><span className={`status-badge ${agentRun.review_status === "approved" ? "status-green" : ""}`}>{reportReviewLabel(agentRun.review_status)}</span></div>
      {historicalReport && <div className="analysis-insight">Historical analysis: its assumptions and evidence are frozen and may differ from the current underwriting form.</div>}
      <div className="report-hero-metrics"><div><span>Investment score</span><strong>{agentRun.report.score.score === null ? "—" : agentRun.report.score.score.toFixed(1)}<small>/100</small></strong><p>Rule-based screening assessment</p></div><div><span>Market rent median</span><strong>{agentRun.report.market.rent_median !== null ? usd(agentRun.report.market.rent_median) : "N/A"}</strong><p>{agentRun.report.market.comparable_count} rental comparables</p></div><div><span>Downside cash flow</span><strong className={agentRun.report.risk.downside_scenario.annual_cash_flow < 0 ? "negative" : ""}>{usd(agentRun.report.risk.downside_scenario.annual_cash_flow)}</strong><p>Annual · modeled stress case</p></div></div>
      <div className="report-summary-block"><h4>Executive assessment</h4><p>{agentRun.report.summary}</p></div>
      {agentRun.report.due_diligence && <div className="evidence-report">
        <div className="subsection-heading"><ShieldCheck size={18}/><h4>Evidence consistency checks</h4><span className="item-count">{agentRun.report.due_diligence.conflicts.length}</span></div>
        <div className={`evidence-status ${agentRun.report.due_diligence.human_escalation_required ? "evidence-warning" : ""}`}>
          {agentRun.report.due_diligence.human_escalation_required ? "Unresolved conflicts — human verification required" : "No material cross-source conflict detected"}
        </div>
        {agentRun.report.due_diligence.conflicts.map(c => <div className="evidence-conflict" key={c.code}>
          <span className={`severity-pill ${c.severity}`}>{c.severity}</span>
          <div><strong>{c.code.replaceAll("_"," ")}</strong><p>{c.message}</p><small>Review area: {c.review_area} · Evidence: {c.evidence_ids.join(", ") || "none"}</small></div>
        </div>)}
        <h5>Independent underwriting scenarios</h5>
        <div className="evidence-scenarios">{agentRun.report.due_diligence.scenarios.map(sc => <div key={sc.label}>
          <span>{sc.label.replaceAll("_", " ")}</span><strong>{usd(sc.annual_cash_flow)}</strong>
          <small>Annual cash flow · Rent {usd(sc.monthly_rent)}/mo · Repairs {usd(sc.upfront_renovation)}</small>
        </div>)}</div>
        <p className="source-caption">{agentRun.report.due_diligence.review_instructions}</p>
        <p className="tiny-legal">{agentRun.report.due_diligence.source_notice}</p>
      </div>}
      <div className="report-subsection"><div className="subsection-heading"><ShieldAlert size={18}/><h4>Material risk findings</h4><span className="item-count">{agentRun.report.risk.findings.length}</span></div>
        {agentRun.report.risk.findings.length ? <div className="risk-list">{agentRun.report.risk.findings.map(r => <div className="risk-row" key={r.code}><span className={`severity-pill ${r.severity.toLowerCase()}`}>{r.severity}</span><div><strong>{r.code.replaceAll("_", " ").toLowerCase()}</strong><p>{r.message}</p></div></div>)}</div> : <p className="text-muted">No automatic material risks were detected for these submitted assumptions.</p>}
      </div>
      <div className="report-subsection"><div className="subsection-heading"><Layers3 size={18}/><h4>Supporting evidence</h4></div><p className="text-muted">Referenced rental comparables: {agentRun.report.market.comparable_ids.join(", ") || "none available"}.</p><p className="text-muted">{agentRun.report.market.commentary}</p></div>
      <div className="scoring-detail"><h4>Screening score composition</h4>{Object.entries(agentRun.report.score.weights).map(([name, weight]) => <div className="score-line" key={name}><span>{name.replaceAll("_"," ")}</span><div className="score-line-track"><div style={{width:`${Math.min(100,Math.max(0,agentRun.report!.score.subscores[name] ?? 0))}%`}} /></div><small>{Math.round(weight * (weight <= 1 ? 100 : 1))}% weight</small></div>)}</div>
      <p className="source-caption">Evidence disclosure: the available comparable properties are synthetic demonstration records. These projections are not verified market valuations or realized returns.</p>
    </section>
    {renderReviewPanel()}
  </> : <div className="empty-state"><div className="empty-icon"><FileText size={28}/></div><h3>No report selected</h3><p>Run an investment screening or open a report from history to inspect the findings and record a review.</p><button type="button" className="primary-button" onClick={runScreening} disabled={agentBusy}>{agentBusy ? "Running screening…" : "Start investment screening"}<ArrowRight size={17}/></button></div>;

  return <div className="client-app">
    <aside className="client-sidebar">
      <div className="client-brand"><div className="client-brand-icon"><Building2 size={23}/></div><div><strong>ALDERPEAK</strong><span>RESIDENTIAL CAPITAL</span></div></div>
      <div className="sidebar-section-label">ACQUISITIONS</div>
      <nav aria-label="Investment workspace" className="client-nav">{navItems.map(item => <button key={item.id} type="button" className={`client-nav-item ${activeView === item.id ? "selected" : ""}`} onClick={() => setActiveView(item.id)}><item.icon size={19} strokeWidth={1.8}/><span>{item.name}</span>{activeView === item.id && <span className="nav-active-marker"/>}</button>)}</nav>
      <div className="sidebar-lower"><div className="sidebar-property-icon"><Home size={19}/></div><div><span className="small-label">CURRENT ASSET</span><strong>DFW-001</strong><p>Dallas · Texas</p></div></div>
      <div className="sidebar-source">Market evidence shown in this workspace is synthetic sample data.</div>
    </aside>

    <div className="client-main">
      <header className="client-topbar">
        <div className="breadcrumbs"><span>Acquisitions</span><ChevronRight size={14}/><strong>{viewTitles[activeView]}</strong></div>
        <div className="topbar-actions"><span className="topbar-location"><MapPin size={15}/> Dallas–Fort Worth, TX</span><span className="topbar-divider"/><div className="workspace-avatar"><Building2 size={18}/></div></div>
      </header>
      <div className="mobile-nav" aria-label="Mobile workspace navigation">{navItems.map(item => <button key={item.id} className={activeView === item.id ? "selected" : ""} onClick={() => setActiveView(item.id)}>{item.name}</button>)}</div>
      <main className="client-page">
        <div className="page-heading"><div><span className="overline">ALDERPEAK / INVESTMENT INTELLIGENCE</span><h1>{viewTitles[activeView]}</h1><p>{activeView === "overview" ? "A clear view of the opportunity, its economics, and what needs attention." : activeView === "underwriting" ? "Model acquisition economics with transparent, editable assumptions." : activeView === "market" ? "Evaluate rental support, comparable evidence, and sensitivity to assumptions." : activeView === "reports" ? "Review a documented investment assessment and record the team’s decision." : "Follow the analysis steps and supporting records for every decision."}</p></div>
          <button type="button" className="primary-button heading-cta" onClick={runScreening} disabled={agentBusy || calculating}><Play size={16}/>{agentBusy ? "Analyzing…" : "Run screening"}</button></div>

        {activeView === "reports" && <section className="section-card evidence-controls">
          <div className="section-card-head"><div><span className="overline">EVIDENCE CONSISTENCY REVIEW</span><h3>Challenge the investment assumptions</h3><p>Enter fictional lease and inspection claims to test evidence and budget consistency.</p></div>
            <label className="evidence-switch"><input type="checkbox" checked={dueDiligenceEnabled} onChange={e => {setDueDiligenceEnabled(e.target.checked);inputVersion.current += 1;setAgentRun(null);}}/> Enable evidence checks</label></div>
          <div className="evidence-entry">
            <label>Claimed monthly lease rent ($)<input aria-label="Synthetic claimed lease rent" type="number" min="0" step="0.01" placeholder="e.g. 3500" value={leaseRentClaim} disabled={!dueDiligenceEnabled} onChange={e => {setLeaseRentClaim(e.target.value);inputVersion.current += 1;setAgentRun(null);}} /></label>
            <label>Inspection repair estimate ($)<input aria-label="Synthetic inspection cost" type="number" min="0" step="0.01" placeholder="e.g. 24000" value={repairCostClaim} disabled={!dueDiligenceEnabled} onChange={e => {setRepairCostClaim(e.target.value);inputVersion.current += 1;setAgentRun(null);}} /></label>
            <button type="button" className="outline-button" disabled={agentBusy} onClick={() => {
              changeValue("monthly_rent", "3500"); setLeaseRentClaim("3500"); setRepairCostClaim("24000");
            }}>Load conflict demo</button>
            <button type="button" className="primary-button" disabled={agentBusy} onClick={runScreening}><Play size={15}/> {agentBusy ? "Running…" : "Run evidence analysis"}</button>
          </div>
          <p className="source-caption">All claims are manually entered synthetic examples; uploading or verifying lease/inspection documents is not implemented.</p>
        </section>}

        <section className="asset-hero" aria-label="Property overview">
          <div className="asset-main"><div className="asset-badges"><span className="asset-id">ASSET DFW-001</span><span className="asset-type">SINGLE-FAMILY RENTAL</span></div><h2>Dallas single-family residence</h2><div className="asset-meta"><span><MapPin size={15}/> Dallas, Texas</span><span>3 Beds</span><span>2 Baths</span><span>1,740 sq ft</span></div></div>
          <div className="asset-architect" aria-hidden="true"><svg viewBox="0 0 260 140" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M0 128H260M23 128V81L89 29L155 81V128M43 128V87L89 52L135 87V128M69 128V103H108V128M169 128V49H241V128M169 64H241M186 81H204V102H186M217 81H234V102H217M200 49V24H222V49M155 128H260" stroke="currentColor" strokeWidth="1.5"/><path d="M0 106H14M231 128V101M243 128V106" stroke="currentColor" strokeWidth="1.1"/></svg></div>
          <div className="asset-price"><span>ASKING PRICE</span><strong>{usd(values.purchase_price)}</strong><div className="asset-review-dot"><i/>{caseStatusLabel}</div></div>
        </section>

        {activeView === "overview" && <div className="view-stack">
          {renderMetrics()}
          <div className="overview-main-grid"><section className="section-card overview-financial"><div className="section-card-head"><div><span className="overline">CASH FLOW MODEL</span><h3>Investment economics</h3><p>Year-one, pre-tax operating and financing assumptions.</p></div><button className="text-button" onClick={() => setActiveView("underwriting")}>Edit model <ArrowRight size={15}/></button></div>{renderBreakdown()}</section>
            <section className="section-card market-signal"><div className="section-card-head"><div><span className="overline">MARKET SIGNAL</span><h3>Rental support</h3></div><Layers3 size={22}/></div><div className="signal-value">{compMedian === null ? "—" : usd(compMedian)}<small> / month</small></div><p className="signal-caption">Median rent from {validComparableCount} valid comparable records</p><div className={`variance-badge ${rentVariance !== null && rentVariance > 10 ? "variance-warning" : ""}`}>{rentVariance === null ? "Market comparison unavailable" : `${rentVariance >= 0 ? "+" : ""}${rentVariance.toFixed(1)}% against comparable median`}</div><p className="signal-note">{rentVariance !== null && rentVariance > 10 ? "The proposed rental assumption exceeds the current evidence set. Validate this before relying on the return estimate." : "Review the available evidence before confirming the underwriting rent."}</p><button className="text-button" onClick={() => setActiveView("market")}>Explore market evidence <ArrowRight size={15}/></button></section></div>
          <div className="overview-bottom-grid"><section className="section-card"><div className="section-card-head"><div><span className="overline">WORKFLOW</span><h3>Acquisition readiness</h3></div></div><div className="readiness-list"><div><CheckCircle2 size={18} className="ready-yes"/><span>Property assumptions</span><strong>Entered</strong></div><div><CheckCircle2 size={18} className="ready-yes"/><span>Financial underwriting</span><strong>{results ? "Calculated" : "Pending"}</strong></div><div><span className="status-circle"/><span>Market evidence</span><strong>{comparables.length ? `${comparables.length} records` : "Not available"}</strong></div><div><span className="status-circle"/><span>Screening report</span><strong>{agentRun?.report ? "Available" : "Not generated"}</strong></div><div><span className="status-circle"/><span>Review decision</span><strong>{caseStatusLabel}</strong></div></div></section>
            <section className="section-card"><div className="section-card-head"><div><span className="overline">RECENT RECORDS</span><h3>Latest investment reports</h3></div><button className="text-button" onClick={() => setActiveView("reports")}>View all <ArrowRight size={15}/></button></div><div className="record-list">{reportHistory.length ? reportHistory.slice(0,3).map(r => <button key={r.execution_id} type="button" onClick={() => {setActiveView("reports");void openHistoricalReport(r.execution_id);}}><div><strong>Investment screening #{r.execution_id.slice(0,8)}</strong><small>{new Date(r.created_at).toLocaleDateString("en-US")} · {reportReviewLabel(r.review_status)}</small></div><span>{r.report_score === null ? "—" : `${r.report_score}/100`} <ChevronRight size={15}/></span></button>) : <p className="text-muted">No reports yet. Run the first screening to create an investment record.</p>}</div></section></div>
        </div>}

        {activeView === "underwriting" && <div className="underwriting-layout">
          <div className="view-stack"><form className="section-card underwriting-form" onSubmit={onSubmit}><div className="section-card-head"><div><span className="overline">UNDERWRITING ASSUMPTIONS</span><h3>Acquisition financial model</h3><p>Updates recalculate automatically. Saved versions preserve earlier assumptions.</p></div><SlidersHorizontal size={20}/></div>
            {fieldGroups.map((group,i) => <div className="new-field-section" key={group.title}><div className="field-title-row"><span className="field-index">0{i+1}</span><div><h4>{group.title}</h4><p>{group.subtitle}</p></div></div><div className="new-input-grid">{group.fields.map(([key,label,suffix]) => <label key={key} className="new-input"><span>{label}</span><div className="number-input">{suffix === "$" && <i>$</i>}<input type="number" inputMode="decimal" min="0" max={suffix === "%" ? "100" : undefined} step={key === "loan_term_years" ? "1" : "0.01"} value={values[key]} onChange={e => changeValue(key,e.target.value)} required/>{suffix !== "$" && <i>{suffix}</i>}</div></label>)}</div></div>)}
            <div className="form-button-bar"><span><CheckCircle2 size={16}/> Financial results are generated by a verified calculation engine.</span><div><button type="button" className="outline-button" disabled={saving || calculating} onClick={() => void saveAnalysis()}><Save size={16}/>{saving ? "Saving…" : "Save version"}</button><button type="submit" className="primary-button" disabled={calculating}><Calculator size={16}/>{calculating ? "Calculating…" : "Recalculate"}</button></div></div>{(saveNotice || saveError) && <p className={saveError ? "inline-error" : "success-line"}>{saveError || saveNotice}</p>}</form>
            <section className="section-card"><div className="section-card-head"><div><span className="overline">VERSION HISTORY</span><h3>Saved assumptions</h3></div><History size={20}/></div><div className="record-list">{!historyAvailable && <p className="text-muted">Saved versions are temporarily unavailable.</p>}{historyAvailable && !savedAnalyses.length && <p className="text-muted">No saved versions yet.</p>}{savedAnalyses.slice(0,12).map(r=><button key={r.id} type="button" onClick={() => void restoreAnalysis(r.id)}><div><strong>Underwriting version #{r.id.slice(0,8)}</strong><small>{new Date(r.created_at).toLocaleString("en-US")}</small></div><span className={r.annual_cash_flow < 0 ? "negative" : ""}>{usd(r.annual_cash_flow)} <ChevronRight size={15}/></span></button>)}</div></section></div>
          <div className="view-stack sticky-summary"><section className="section-card"><div className="section-card-head"><div><span className="overline">LIVE RETURNS</span><h3>Underwriting snapshot</h3></div></div>{results ? <div className="side-metric-grid"><div><span>Net operating income</span><strong>{usd(results.net_operating_income)}</strong></div><div><span>Annual cash flow</span><strong className={results.annual_cash_flow < 0 ? "negative" : ""}>{usd(results.annual_cash_flow)}</strong></div><div><span>Cap rate</span><strong>{percent(results.cap_rate_pct)}</strong></div><div><span>Cash-on-cash</span><strong>{percent(results.cash_on_cash_pct)}</strong></div></div> : <p className="text-muted">{calculating ? "Recalculating…" : error || "Waiting for financial results…"}</p>}{renderBreakdown()}</section><div className="next-step-card"><span>READY TO PROCEED?</span><h3>Validate the complete investment case</h3><p>Run market, financial and risk checks against this set of assumptions.</p><button className="primary-button" type="button" onClick={runScreening} disabled={agentBusy || calculating}>Run investment screening <ArrowRight size={16}/></button></div></div>
        </div>}

        {activeView === "market" && <div className="view-stack"><div className="market-summary-grid"><div className="market-summary-main"><span>COMPARABLE RENT MEDIAN</span><strong>{compMedian === null ? "—" : usd(compMedian)}<small> / month</small></strong><p>Derived from available comparable observations</p></div><div><span>YOUR RENT ASSUMPTION</span><strong>{usd(values.monthly_rent)}</strong><p>Underwriting input</p></div><div><span>RENT DIFFERENCE</span><strong className={rentVariance !== null && rentVariance > 10 ? "negative" : ""}>{rentVariance === null ? "—" : `${rentVariance >= 0 ? "+" : ""}${rentVariance.toFixed(1)}%`}</strong><p>Versus comparable median</p></div></div>
          {rentVariance !== null && rentVariance > 10 && <div className="market-warning"><ShieldAlert size={21}/><div><strong>Rent assumption requires support</strong><p>Your assumed monthly rent is significantly higher than the current comparable median. Review additional evidence before treating projected cash flow as achievable.</p></div></div>}
          <section className="section-card"><div className="section-card-head"><div><span className="overline">RENTAL EVIDENCE</span><h3>Comparable property set</h3><p>Source and property attributes used to assess potential rental income.</p></div><span className="count-pill">{comparables.length} comparables</span></div>{renderComparableTable()}<div className="source-footnote"><ShieldCheck size={16}/> All records shown are synthetic examples, not live MLS, verified leases, or current market observations.</div></section>
          {renderScenarioComparison()}
        </div>}

        {activeView === "reports" && <div className="reports-layout"><div className="view-stack"><section className="section-card screening-controls"><div className="section-card-head"><div><span className="overline">INVESTMENT DUE DILIGENCE</span><h3>Property screening</h3><p>Coordinated listing checks, market analysis, deterministic finance, and risk assessment.</p></div><span className="status-badge">{agentBusy ? "In progress" : agentRun ? "Completed" : "Ready"}</span></div><button type="button" className="primary-button screen-action" disabled={agentBusy || calculating} onClick={runScreening}><Play size={17}/>{agentBusy ? "Preparing your assessment…" : "Run investment screening"}</button>{agentError && <div className="inline-error">{agentError}</div>}
              <div className="checks-list">{[
                ["Property details","Listing and assumptions verification"],
                ["Rental market","Comparable selection and rental support"],
                ["Financial assessment","Deterministic model calculations"],
                ["Risk review","Stress scenario and red flags"],
                ["Report verification","Evidence-backed screening summary"],
              ].map(([name,description],i)=><div className="check-item" key={name}><div className={`check-symbol ${agentRun ? "completed" : ""}`}>{agentRun ? <CheckCircle2 size={17}/> : <span>{i+1}</span>}</div><div><strong>{name}</strong><p>{description}</p></div><span className="check-status">{agentRun ? "Completed" : "Awaiting run"}</span></div>)}</div>
              <p className="process-caption">Automated screening supports analyst judgment; investment approval remains with the acquisition team.</p></section>
            {renderReport()}</div>
            <aside className="view-stack reports-rail"><section className="section-card"><div className="section-card-head"><div><span className="overline">REPORT LIBRARY</span><h3>Analysis history</h3></div></div><div className="history-list">{reportHistory.length ? reportHistory.slice(0,20).map(r => <button type="button" className={agentRun?.id === r.execution_id ? "is-current" : ""} key={r.execution_id} onClick={() => void openHistoricalReport(r.execution_id)}><div className="history-item-icon"><FileText size={17}/></div><div><strong>Screening #{r.execution_id.slice(0,8)}</strong><small>{new Date(r.created_at).toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric"})}</small><span>{reportReviewLabel(r.review_status)}</span></div><b>{r.report_score === null ? "—" : `${r.report_score}/100`}</b></button>) : <p className="text-muted">Your completed investment screenings will appear here.</p>}</div></section><div className="records-note"><ShieldCheck size={21}/><div><strong>Source transparency</strong><p>The current property and market data are synthetic and intended for evaluation, not live underwriting decisions.</p></div></div></aside>
          </div>}

        {activeView === "activity" && <div className="activity-layout"><section className="section-card"><div className="section-card-head"><div><span className="overline">DECISION AUDIT</span><h3>Screening activity</h3><p>Recorded verification steps and processing details for the selected analysis.</p></div><Activity size={21}/></div>{agentRun && agentRun.events.length ? <div className="audit-timeline">{agentRun.events.map(ev => <details className="audit-item" key={`${ev.sequence}-${ev.agent}`}><summary><span className="audit-count">{ev.sequence}</span><div><strong>{ev.agent === "ReportVerifier" ? "Report verification" : `${ev.agent} review`}</strong><p>{ev.action.replaceAll("_"," ")}</p></div><span className="audit-time">{ev.elapsed_ms.toFixed(0)} ms <ChevronDown size={15}/></span></summary><div className="audit-details"><p><strong>Recorded outcome:</strong> {ev.action.replaceAll("_"," ")}</p><p>Additional underlying evidence and tool records are retained with the execution history.</p></div></details>)}</div> : <div className="empty-state compact"><Activity size={25}/><h3>No audit events selected</h3><p>Run a screening or open a prior report to inspect its recorded steps.</p><button className="outline-button" onClick={() => setActiveView("reports")}>Go to reports <ArrowRight size={15}/></button></div>}</section>
            <aside className="view-stack"><section className="section-card"><div className="section-card-head"><div><span className="overline">ANALYSIS REFERENCE</span><h3>Run details</h3></div></div><div className="reference-list"><div><span>Property</span><strong>DFW-001</strong></div><div><span>Run</span><strong>{agentRun?.id.slice(0,8) ?? "Not selected"}</strong></div><div><span>Status</span><strong>{agentRun?.status ?? "Awaiting screening"}</strong></div><div><span>Review</span><strong>{agentRun ? reportReviewLabel(agentRun.review_status) : "Not recorded"}</strong></div><div><span>Completed steps</span><strong>{agentRun?.events.length ?? 0}</strong></div></div></section><section className="section-card"><div className="section-card-head"><div><span className="overline">SELECT REPORT</span><h3>Historical activity</h3></div></div><div className="history-list">{reportHistory.slice(0,8).map(r=><button key={r.execution_id} type="button" onClick={()=>void openHistoricalReport(r.execution_id)}><div><strong>Run {r.execution_id.slice(0,8)}</strong><small>{new Date(r.created_at).toLocaleString("en-US")}</small></div><ChevronRight size={16}/></button>)}</div></section></aside></div>}

        <footer className="client-footer"><span>ALDERPEAK RESIDENTIAL CAPITAL</span><span>Preliminary investment screening · Source data labeled where synthetic · Not a property appraisal</span></footer>
      </main>
    </div>
  </div>;
}
