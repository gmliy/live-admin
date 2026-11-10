"""file sizes exceed 32-bit integer

Revision ID: 006
Revises: 005
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "006"
down_revision: Union[str, None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "recording_files",
        "size_bytes",
        existing_type=sa.Integer(),
        type_=sa.BigInteger(),
        existing_nullable=False,
        postgresql_using="size_bytes::bigint",
    )
    op.alter_column(
        "upload_jobs",
        "bytes_total",
        existing_type=sa.Integer(),
        type_=sa.BigInteger(),
        existing_nullable=True,
        postgresql_using="bytes_total::bigint",
    )
    op.alter_column(
        "upload_jobs",
        "bytes_uploaded",
        existing_type=sa.Integer(),
        type_=sa.BigInteger(),
        existing_nullable=True,
        postgresql_using="bytes_uploaded::bigint",
    )


def downgrade() -> None:
    op.alter_column(
        "recording_files",
        "size_bytes",
        existing_type=sa.BigInteger(),
        type_=sa.Integer(),
        existing_nullable=False,
        postgresql_using="size_bytes::integer",
    )
    op.alter_column(
        "upload_jobs",
        "bytes_total",
        existing_type=sa.BigInteger(),
        type_=sa.Integer(),
        existing_nullable=True,
        postgresql_using="bytes_total::integer",
    )
    op.alter_column(
        "upload_jobs",
        "bytes_uploaded",
        existing_type=sa.BigInteger(),
        type_=sa.Integer(),
        existing_nullable=True,
        postgresql_using="bytes_uploaded::integer",
    )
