"""per-rule operational telemetry

Revision ID: 003_ops
Revises: 002_worker
Create Date: 2026-03-29

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003_ops"
down_revision: Union[str, None] = "002_worker"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "alert_rules",
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "alert_rules",
        sa.Column("last_seen_price", sa.Numeric(precision=18, scale=4), nullable=True),
    )
    op.add_column(
        "alert_rules",
        sa.Column("last_triggered_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "alert_rules",
        sa.Column("last_error", sa.String(length=512), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("alert_rules", "last_error")
    op.drop_column("alert_rules", "last_triggered_at")
    op.drop_column("alert_rules", "last_seen_price")
    op.drop_column("alert_rules", "last_checked_at")
