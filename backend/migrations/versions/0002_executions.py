"""Execution metadata and inspectable analysis event traces.

Revision ID: 0002_executions
Revises: 0001_properties
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_executions"
down_revision = "0001_properties"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agent_executions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("analysis_id", sa.String(36), sa.ForeignKey("analysis_runs.id"), nullable=False),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("execution_mode", sa.String(30), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False),
        sa.Column("report_snapshot", sa.JSON(), nullable=True),
        sa.Column("error_code", sa.String(80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_agent_executions_analysis_id", "agent_executions", ["analysis_id"])
    op.create_table(
        "agent_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("execution_id", sa.String(36), sa.ForeignKey("agent_executions.id"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("agent", sa.String(50), nullable=False),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("elapsed_ms", sa.Numeric(12, 1), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("llm_used", sa.Boolean(), nullable=False),
        sa.Column("tokens", sa.Integer(), nullable=False),
        sa.Column("model_error", sa.String(100), nullable=True),
    )
    op.create_index("ix_agent_events_execution_id", "agent_events", ["execution_id"])


def downgrade():
    op.drop_index("ix_agent_events_execution_id", table_name="agent_events")
    op.drop_table("agent_events")
    op.drop_index("ix_agent_executions_analysis_id", table_name="agent_executions")
    op.drop_table("agent_executions")
