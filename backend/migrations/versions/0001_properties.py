"""Property evidence and immutable financial analysis snapshots.

Revision ID: 0001_properties
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_properties"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "properties",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=2), nullable=False),
        sa.Column("country", sa.String(length=3), nullable=False),
        sa.Column("property_type", sa.String(length=60), nullable=False),
        sa.Column("bedrooms", sa.Integer(), nullable=False),
        sa.Column("bathrooms", sa.Numeric(4, 1), nullable=False),
        sa.Column("interior_sqft", sa.Integer(), nullable=False),
        sa.Column("asking_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("estimated_monthly_rent", sa.Numeric(14, 2), nullable=True),
        sa.Column("source_type", sa.String(length=30), nullable=False),
        sa.Column("source_label", sa.Text(), nullable=False),
        sa.Column("source_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "rental_comparables",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("property_id", sa.String(length=64), sa.ForeignKey("properties.id"), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=False),
        sa.Column("bedrooms", sa.Integer(), nullable=False),
        sa.Column("bathrooms", sa.Numeric(4, 1), nullable=False),
        sa.Column("interior_sqft", sa.Integer(), nullable=False),
        sa.Column("monthly_rent", sa.Numeric(14, 2), nullable=False),
        sa.Column("source_type", sa.String(length=30), nullable=False),
        sa.Column("source_label", sa.Text(), nullable=False),
        sa.Column("source_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rental_comparables_property_id", "rental_comparables", ["property_id"])
    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("property_id", sa.String(length=64), sa.ForeignKey("properties.id"), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("calculator_version", sa.String(length=40), nullable=False),
        sa.Column("property_snapshot", sa.JSON(), nullable=False),
        sa.Column("input_snapshot", sa.JSON(), nullable=False),
        sa.Column("financial_snapshot", sa.JSON(), nullable=False),
        sa.Column("input_warnings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_analysis_runs_property_id", "analysis_runs", ["property_id"])


def downgrade():
    op.drop_index("ix_analysis_runs_property_id", table_name="analysis_runs")
    op.drop_table("analysis_runs")
    op.drop_index("ix_rental_comparables_property_id", table_name="rental_comparables")
    op.drop_table("rental_comparables")
    op.drop_table("properties")
