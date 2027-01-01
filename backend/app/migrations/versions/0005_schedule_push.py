"""schedule_push"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

TABLE = "push_subscriptions"


def upgrade() -> None:
    for name, default in (("prices", "true"), ("schedule", "false")):
        op.add_column(
            TABLE, sa.Column(name, sa.Boolean(), server_default=sa.text(default), nullable=False)
        )
    op.add_column(
        TABLE,
        sa.Column(
            "told",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.execute("delete from push_subscriptions where not prices")  # 옛 앱은 모두 가격 알림으로 안다
    for name in ("told", "schedule", "prices"):
        op.drop_column(TABLE, name)
