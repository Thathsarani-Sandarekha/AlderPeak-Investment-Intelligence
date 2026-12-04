"""Deterministic printable underwriting report. No LLM, no external resources."""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

NAVY = colors.HexColor("#122B43")
TEAL = colors.HexColor("#157C83")
MID = colors.HexColor("#576F83")
LIGHT = colors.HexColor("#F2F6F8")
LINE = colors.HexColor("#DAE4EA")
ROSE = colors.HexColor("#A92C4A")


def _plain(value: object) -> str:
    return escape(str(value if value is not None else "Not available"))


def _money(value: object) -> str:
    if value is None:
        return "N/A"
    try:
        return f"-${abs(float(value)):,.2f}" if float(value) < 0 else f"${float(value):,.2f}"
    except (ValueError, TypeError):
        return "N/A"


def _pct(value: object) -> str:
    return f"{float(value):.2f}%" if value is not None else "N/A"


def create_investment_pdf(*, execution_id: str, analysis_id: str,
                          report: dict, property_snapshot: dict,
                          financial_inputs: dict, financial_metrics: dict,
                          review: dict | None = None,
                          created_at: datetime | None = None) -> bytes:
    """Renders immutable run evidence and an optional appended human decision.

    Reports are first-year, synthetic-data screening documents, not certified
    appraisals or financing decisions. Any missing fields are identified, never made up.
    """
    stream = BytesIO()
    pdf = SimpleDocTemplate(stream, pagesize=letter,
        leftMargin=0.67 * inch, rightMargin=0.67 * inch,
        topMargin=0.66 * inch, bottomMargin=0.66 * inch,
        title=f"AlderPeak Investment Screening - {execution_id[:8]}",
        author="AlderPeak Residential Intelligence (fictional demo)")
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="APTitle", fontName="Helvetica-Bold", fontSize=20, leading=25, textColor=NAVY, spaceAfter=8))
    styles.add(ParagraphStyle(name="APSub", fontName="Helvetica", fontSize=9, leading=14, textColor=MID, spaceAfter=7))
    styles.add(ParagraphStyle(name="APSection", fontName="Helvetica-Bold", fontSize=12, leading=16, textColor=NAVY, spaceBefore=14, spaceAfter=7))
    styles.add(ParagraphStyle(name="APBody", fontName="Helvetica", fontSize=9, leading=14, textColor=NAVY, spaceAfter=7))
    styles.add(ParagraphStyle(name="APCell", fontName="Helvetica", fontSize=8, leading=11, textColor=NAVY))
    styles.add(ParagraphStyle(name="APSmall", fontName="Helvetica", fontSize=8, leading=12, textColor=MID, spaceAfter=5))
    styles.add(ParagraphStyle(name="APFlag", fontName="Helvetica-Bold", fontSize=9, leading=13, textColor=ROSE, spaceAfter=8))

    def p(text: object, style="APBody"):
        return Paragraph(_plain(text), styles[style])

    def section(title: str):
        story.append(p(title, "APSection"))

    def details(rows: list[tuple[str, str]]):
        cells = [[p(label, "APCell"), p(value, "APCell")] for label, value in rows]
        table = Table(cells, colWidths=[2.25 * inch, 4.05 * inch], hAlign="LEFT")
        table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
            ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, LIGHT]),
            ("LINEBELOW", (0, 0), (-1, -1), 0.3, LINE),
            ("LEFTPADDING", (0, 0), (-1, -1), 9),
            ("RIGHTPADDING", (0, 0), (-1, -1), 9),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]))
        story.append(table)

    story: list = []
    today = created_at or datetime.now(timezone.utc)
    decision = review["decision"] if review else "PENDING HUMAN REVIEW"
    story.append(p("ALDERPEAK  /  RESIDENTIAL INTELLIGENCE", "APSmall"))
    story.append(p("Investment Screening Report", "APTitle"))
    story.append(p("Fictional US rental-property acquisition workflow | Synthetic / user-provided evidence only", "APSub"))
    story.append(HRFlowable(width="100%", thickness=1.5, color=TEAL))
    story.append(Spacer(1, 12))
    status = decision.upper().replace("_", " ")
    story.append(p(f"Review status: {status}", "APFlag" if review is None else "APBody"))
    details([
        ("Property", f"{property_snapshot.get('title', 'Unspecified')} ({property_snapshot.get('id', '')})"),
        ("Market", f"{property_snapshot.get('city', 'Unknown')}, {property_snapshot.get('state', '')}, USA"),
        ("Purchase asking price", _money(financial_inputs.get("purchase_price"))),
        ("Report ID", execution_id),
        ("Linked analysis ID", analysis_id),
        ("Screening run date (UTC)", today.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")),
    ])
    section("1  Executive screening summary")
    story.append(p(report.get("summary") or "No narrative summary available."))
    story.append(p("Screening recommendation: " + str(report.get("recommendation", "unavailable")).replace("_", " ")))
    section("2  Property and assumptions")
    details([
        ("Property type", str(property_snapshot.get("property_type", "N/A"))),
        ("Bedroom / bathroom count", f"{property_snapshot.get('bedrooms', '?')} beds / {property_snapshot.get('bathrooms', '?')} baths"),
        ("Interior area", f"{property_snapshot.get('interior_sqft', '?')} sq ft"),
        ("Monthly rent assumption", _money(financial_inputs.get("monthly_rent"))),
        ("Vacancy / collection loss", _pct(financial_inputs.get("vacancy_pct"))),
        ("Down payment", _pct(financial_inputs.get("down_payment_pct"))),
        ("Interest rate", _pct(financial_inputs.get("annual_interest_rate_pct"))),
        ("Loan term", f"{financial_inputs.get('loan_term_years', 'N/A')} years"),
        ("Property source", f"{property_snapshot.get('source_type', 'unknown')} - {property_snapshot.get('source_label', 'unspecified')}"),
    ])
    section("3  Rental comparable evidence")
    market = report.get("market") or {}
    details([
        ("Comparable observations", str(market.get("comparable_count", 0))),
        ("Rental range (per month)", f"{_money(market.get('rent_min'))} - {_money(market.get('rent_max'))}"),
        ("Median comparable rent", _money(market.get("rent_median"))),
        ("Rent premium over median", _pct(market.get("rent_premium_pct"))),
        ("Comparable IDs", ", ".join(map(str, market.get("comparable_ids") or [])) or "None"),
    ])
    evidence = (report.get("evidence_snapshot") or {}).get("comparables") or []
    if evidence:
        story.append(Spacer(1, 7))
        for comp in evidence[:15]:
            story.append(p(f"{comp.get('id', 'Unknown')}: {_money(comp.get('monthly_rent'))}/mo; "
                           f"{comp.get('bedrooms', '?')} beds; {comp.get('interior_sqft', '?')} sq ft; "
                           f"source: {comp.get('source_type', 'unknown')} "
                           f"({comp.get('source_label', 'no label')}); date: {comp.get('source_date') or 'unknown'}", "APSmall"))
    else:
        story.append(p("Historical runs may have only comparable IDs; full comparable source snapshots were not recorded.", "APSmall"))

    section("4  Deterministic financial underwriting")
    m = financial_metrics
    details([
        ("Effective gross income / year", _money(m.get("effective_gross_income"))),
        ("Operating expenses / year", _money(m.get("total_operating_expenses"))),
        ("Net operating income (NOI)", _money(m.get("net_operating_income"))),
        ("Capitalization rate", _pct(m.get("cap_rate_pct"))),
        ("Annual debt service", _money(m.get("annual_debt_service"))),
        ("Annual capital reserve", _money(m.get("annual_capex_reserve"))),
        ("Pre-tax annual cash flow", _money(m.get("annual_cash_flow"))),
        ("Cash-on-cash return", _pct(m.get("cash_on_cash_pct"))),
        ("Debt service coverage (DSCR)", (f"{float(m['dscr']):.2f}x" if m.get("dscr") is not None else "N/A - no debt")),
        ("Initial cash invested", _money(m.get("initial_cash_invested"))),
    ])
    story.append(p("NOI excludes debt service and capital reserve; this is a year-one, pre-tax model.", "APSmall"))

    section("5  Downside and identified risks")
    downside = (report.get("risk") or {}).get("downside_scenario") or {}
    details([
        ("Downside rent / month", _money(downside.get("monthly_rent"))),
        ("Downside vacancy", _pct(downside.get("vacancy_pct"))),
        ("Downside annual cash flow", _money(downside.get("annual_cash_flow"))),
    ])
    for finding in (report.get("risk") or {}).get("findings") or []:
        story.append(p(f"[{finding.get('severity', '?').upper()}] {finding.get('code', 'RISK')}: {finding.get('message', '')}", "APSmall"))

    evidence_check = report.get("due_diligence") or None
    if evidence_check:
        story.append(PageBreak())  # Keep the complete challenge finding summary together.
        section("6  Evidence consistency review")
        details([
            ("Evidence review outcome", str(evidence_check.get("status", "unknown")).replace("_", " ")),
            ("Human verification", "Required" if evidence_check.get("human_escalation_required") else "Not triggered"),
            ("Additional verification", "Recorded checks: " + ", ".join(sorted((evidence_check.get("rechecks") or {}).keys())) if evidence_check.get("rechecks") else "No independent source verification performed"),
            ("Reviewer action", evidence_check.get("review_instructions", "Standard review")),
        ])
        for finding in (evidence_check.get("conflicts") or [])[:10]:
            story.append(p(
                f"[{finding.get('severity', 'high').upper()}] {finding.get('code', 'CONFLICT')}: "
                f"{finding.get('message', '')} | Evidence IDs: "
                f"{', '.join(finding.get('evidence_ids') or []) or 'none'}", "APSmall"))
        for scenario in (evidence_check.get("scenarios") or [])[:5]:
            story.append(p(
                f"{str(scenario.get('label', '')).replace('_', ' ').title()}: "
                f"Rent {_money(scenario.get('monthly_rent'))}/mo; "
                f"annual cash flow {_money(scenario.get('annual_cash_flow'))}; "
                f"upfront renovation {_money(scenario.get('upfront_renovation'))}", "APSmall"))
        story.append(p(evidence_check.get("source_notice", "No additional evidence verification performed."), "APSmall"))
    section("7  Transparent illustrative deal score" if evidence_check else "6  Transparent illustrative deal score")
    score = report.get("score") or {}
    story.append(p("Score: " + (f"{score['score']}/100" if score.get("score") is not None else "Insufficient evidence")))
    story.append(p("Uncalibrated rules-based screening score; not an investment instruction.", "APSmall"))
    weights = score.get("weights") or {}
    subscores = score.get("subscores") or {}
    if weights:
        details([(k.replace("_", " ").title(), f"Weight {v}% | Factor {subscores.get(k, 'N/A')}/100") for k, v in weights.items()])
    section("8  Source provenance, limitations and human decision" if evidence_check else "7  Source provenance, limitations and human decision")
    story.append(p("Referenced evidence IDs: " + ", ".join(map(str, report.get("evidence_ids") or [])), "APSmall"))
    for limitation in report.get("limitations") or []:
        story.append(p("- " + str(limitation), "APSmall"))
    if review:
        details([
            ("Report review decision", review["decision"].replace("_", " ").title()),
            ("Reviewer (unverified demo name)", review["reviewer"]),
            ("Reviewer notes", review.get("notes") or "None"),
            ("Review revision", str(review.get("version", 1))),
            ("Reviewed at (UTC)", str(review.get("created_at", "Not recorded"))),
        ])
    else:
        story.append(p("No reviewer decision has been recorded. This is an unapproved draft.", "APFlag"))
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=0.8, color=LINE))
    story.append(p("Not an appraisal, lending decision, legal opinion, purchase authorization, or investment advice.", "APSmall"))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.line(48, 42, letter[0]-48, 42)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MID)
        canvas.drawString(48, 29, "ALDERPEAK / SYNTHETIC INVESTMENT SCREENING")
        canvas.drawRightString(letter[0]-48, 29, f"Page {doc.page} | {execution_id[:8]}")
        canvas.restoreState()

    pdf.build(story, onFirstPage=footer, onLaterPages=footer)
    return stream.getvalue()
