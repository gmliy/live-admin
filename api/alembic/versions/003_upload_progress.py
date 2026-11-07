"""upload job progress bytes

Revision ID: 003
Revises: 002
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("upload_jobs", sa.Column("bytes_total", sa.Integer(), nullable=True))
    op.add_column("upload_jobs", sa.Column("bytes_uploaded", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("upload_jobs", "bytes_uploaded")
    op.drop_column("upload_jobs", "bytes_total")
