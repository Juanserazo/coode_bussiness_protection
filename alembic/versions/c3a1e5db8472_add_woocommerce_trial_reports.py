"""Save the WooCommerce trial decision and its immutable PDF."""

import sqlalchemy as sa
from alembic import op

revision = "c3a1e5db8472"
down_revision = "e7a25fe13268"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("woocommerce_inventory", sa.Column("evaluation", sa.JSON(none_as_null=True), nullable=True))
    op.add_column("woocommerce_inventory", sa.Column("report", sa.LargeBinary(), nullable=True))


def downgrade():
    with op.batch_alter_table("woocommerce_inventory") as table:
        table.drop_column("report")
        table.drop_column("evaluation")
