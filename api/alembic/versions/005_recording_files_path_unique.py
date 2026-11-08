"""recording_files.path unique + remove duplicate rows

Revision ID: 005
Revises: 004
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        DELETE FROM upload_jobs uj
        WHERE uj.file_id IN (
            SELECT rf.id
            FROM recording_files rf
            INNER JOIN (
                SELECT path, MIN(id) AS keep_id
                FROM recording_files
                GROUP BY path
                HAVING COUNT(*) > 1
            ) d ON rf.path = d.path AND rf.id <> d.keep_id
        )
        """
    )
    op.execute(
        """
        DELETE FROM recording_files rf
        USING (
            SELECT path, MIN(id) AS keep_id
            FROM recording_files
            GROUP BY path
            HAVING COUNT(*) > 1
        ) d
        WHERE rf.path = d.path AND rf.id <> d.keep_id
        """
    )
    op.create_index("uq_recording_files_path", "recording_files", ["path"], unique=True)


def downgrade() -> None:
    op.drop_index("uq_recording_files_path", table_name="recording_files")
