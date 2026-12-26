"""Group orders: the shared link, its members and their dishes."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "group_orders",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("code", sa.String, nullable=False, unique=True),
        sa.Column(
            "host_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("restaurant_id", sa.String, sa.ForeignKey("restaurants.id"), nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("version", sa.Integer, nullable=False, server_default="0"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("order_id", sa.Integer, sa.ForeignKey("orders.id", ondelete="SET NULL")),
        sa.Column("confirm_hash", sa.String),
        sa.Column("confirm_version", sa.Integer),
        sa.Column("confirm_total", sa.Integer),
        sa.Column("confirm_address", sa.String),
        sa.Column("confirm_stage", sa.Integer),
        sa.Column("confirm_expires", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "group_members",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "group_id",
            sa.Integer,
            sa.ForeignKey("group_orders.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("key_hash", sa.String, unique=True),
        sa.Column("diet", sa.String, nullable=False),
        sa.Column("allergens", sa.ARRAY(sa.String), nullable=False),
        sa.Column("is_host", sa.Boolean, nullable=False),
        sa.CheckConstraint("diet in ('veg','jain','eggetarian','nonveg')", name="ck_member_diet"),
    )
    op.create_table(
        "group_items",
        sa.Column(
            "member_id",
            sa.Integer,
            sa.ForeignKey("group_members.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("dish_id", sa.String, sa.ForeignKey("dishes.id"), primary_key=True),
        sa.Column("quantity", sa.Integer, nullable=False),
        sa.CheckConstraint("quantity between 1 and 50", name="ck_group_quantity"),
    )


def downgrade() -> None:
    for table in ("group_items", "group_members", "group_orders"):
        op.drop_table(table)
