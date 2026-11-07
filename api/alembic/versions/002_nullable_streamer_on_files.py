"""nullable streamer_id on recording_files

Revision ID: 002
Revises: 001
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("recording_files", "streamer_id", existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    op.alter_column("recording_files", "streamer_id", existing_type=sa.Integer(), nullable=False)
