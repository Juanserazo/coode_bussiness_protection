"""Store authorized WooCommerce inventory readings."""

import sqlalchemy as sa
from alembic import op

revision = "e7a25fe13268"
down_revision = "b73a108d2348"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "woocommerce_inventory",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("event_id", sa.String(36), nullable=False),
        sa.Column("observed_at", sa.DateTime(), nullable=False),
        sa.Column("received_at", sa.DateTime(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.UniqueConstraint("asset_id", "event_id", name="unique_woocommerce_event"),
    )
    op.create_index("ix_woocommerce_inventory_asset_id", "woocommerce_inventory", ["asset_id"])


def downgrade():
    op.drop_index("ix_woocommerce_inventory_asset_id", table_name="woocommerce_inventory")
    op.drop_table("woocommerce_inventory")
