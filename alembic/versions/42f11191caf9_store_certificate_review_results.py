"""Store certificate review results."""
import sqlalchemy as sa
from alembic import op


revision = "42f11191caf9"
down_revision = "27e0807db615"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "web_certificate_results",
        sa.Column("selection_id", sa.Integer(), nullable=False),
        sa.Column("observed_at", sa.DateTime(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("verification", sa.Text(), nullable=False),
        sa.Column("reason_code", sa.String(48), nullable=False),
        sa.Column("pdf", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["selection_id"], ["web_control_selections.id"]),
        sa.PrimaryKeyConstraint("selection_id"),
    )


def downgrade():
    op.drop_table("web_certificate_results")
