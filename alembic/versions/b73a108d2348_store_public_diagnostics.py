"""Store public diagnostics."""
import sqlalchemy as sa
from alembic import op


revision = "b73a108d2348"
down_revision = "42f11191caf9"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "public_diagnostics",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("observed_at", sa.DateTime(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("pdf", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_public_diagnostics_company_id", "public_diagnostics", ["company_id"])


def downgrade():
    op.drop_index("ix_public_diagnostics_company_id", table_name="public_diagnostics")
    op.drop_table("public_diagnostics")
