"""upload_jobs user_initiated flag

Revision ID: 004
Revises: 003
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "upload_jobs",
        sa.Column("user_initiated", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("upload_jobs", "user_initiated", server_default=None)


def downgrade() -> None:
    op.drop_column("upload_jobs", "user_initiated")
