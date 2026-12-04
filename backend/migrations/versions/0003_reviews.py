"""Add append-only human review decisions to investment analysis executions.

Revision ID: 0003_reviews
Revises: 0002_executions
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_reviews"
down_revision = "0002_executions"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "investment_reviews",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("execution_id", sa.String(36), sa.ForeignKey("agent_executions.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("decision", sa.String(32), nullable=False),
        sa.Column("reviewer", sa.String(80), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("execution_id", "version", name="uq_investment_reviews_version"),
    )
    op.create_index("ix_investment_reviews_execution_id", "investment_reviews", ["execution_id"])


def downgrade():
    op.drop_index("ix_investment_reviews_execution_id", table_name="investment_reviews")
    op.drop_table("investment_reviews")
