"""add reminder fields to task_items

Revision ID: 59c429be8f2a
Revises: fda476eb8ef1
Create Date: 2026-11-30 21:57:53.019505

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "59c429be8f2a"
down_revision: str | None = "fda476eb8ef1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("task_items", sa.Column("reminder_job_id", sa.BigInteger(), nullable=True))
    op.add_column("task_items", sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "task_items", sa.Column("notify_bot_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.add_column("task_items", sa.Column("notify_chat_id", sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column("task_items", "notify_chat_id")
    op.drop_column("task_items", "notify_bot_id")
    op.drop_column("task_items", "reminded_at")
    op.drop_column("task_items", "reminder_job_id")
