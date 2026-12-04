"""Property evidence records and immutable financial analysis runs."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class PropertyRecord(Base):
    __tablename__ = "properties"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(2), nullable=False)
    country: Mapped[str] = mapped_column(String(3), nullable=False, default="USA")
    property_type: Mapped[str] = mapped_column(String(60), nullable=False)
    bedrooms: Mapped[int] = mapped_column(Integer, nullable=False)
    bathrooms: Mapped[Decimal] = mapped_column(Numeric(4, 1), nullable=False)
    interior_sqft: Mapped[int] = mapped_column(Integer, nullable=False)
    asking_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    estimated_monthly_rent: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_label: Mapped[str] = mapped_column(Text, nullable=False)
    source_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    comparables: Mapped[list["RentalComparable"]] = relationship(back_populates="property", cascade="all, delete-orphan")
    analyses: Mapped[list["AnalysisRun"]] = relationship(back_populates="property")


class RentalComparable(Base):
    __tablename__ = "rental_comparables"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    property_id: Mapped[str] = mapped_column(String(64), ForeignKey("properties.id"), nullable=False, index=True)
    location: Mapped[str] = mapped_column(String(200), nullable=False)
    bedrooms: Mapped[int] = mapped_column(Integer, nullable=False)
    bathrooms: Mapped[Decimal] = mapped_column(Numeric(4, 1), nullable=False)
    interior_sqft: Mapped[int] = mapped_column(Integer, nullable=False)
    monthly_rent: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_label: Mapped[str] = mapped_column(Text, nullable=False)
    source_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    property: Mapped[PropertyRecord] = relationship(back_populates="comparables")


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    property_id: Mapped[str] = mapped_column(String(64), ForeignKey("properties.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="financial_snapshot")
    calculator_version: Mapped[str] = mapped_column(String(40), nullable=False, default="finance-v1")
    # JSON values are written once and never updated by the API.
    property_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    input_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    financial_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    input_warnings: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    property: Mapped[PropertyRecord] = relationship(back_populates="analyses")


class AgentExecution(Base):
    """Each execution links to an immutable financial input snapshot."""
    __tablename__ = "agent_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    analysis_id: Mapped[str] = mapped_column(String(36), ForeignKey("analysis_runs.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    report_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    events: Mapped[list["AgentEvent"]] = relationship(back_populates="execution", cascade="all, delete-orphan")
    reviews: Mapped[list["InvestmentReview"]] = relationship(back_populates="execution")


class AgentEvent(Base):
    __tablename__ = "agent_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    execution_id: Mapped[str] = mapped_column(String(36), ForeignKey("agent_executions.id"), index=True, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    agent: Mapped[str] = mapped_column(String(50), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    elapsed_ms: Mapped[Decimal] = mapped_column(Numeric(12, 1), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False)
    llm_used: Mapped[bool] = mapped_column(nullable=False, default=False)
    tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    model_error: Mapped[str | None] = mapped_column(String(100), nullable=True)

    execution: Mapped[AgentExecution] = relationship(back_populates="events")


class InvestmentReview(Base):
    """Append-only, versioned decision log; does not alter report or analysis snapshots."""
    __tablename__ = "investment_reviews"
    __table_args__ = (UniqueConstraint("execution_id", "version", name="uq_investment_reviews_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    execution_id: Mapped[str] = mapped_column(String(36), ForeignKey("agent_executions.id"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewer: Mapped[str] = mapped_column(String(80), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    execution: Mapped[AgentExecution] = relationship(back_populates="reviews")
