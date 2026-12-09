"""limit time entries to one day

Revision ID: dd2a6bea7ed5
Revises: 5c3273d4d077
"""

from typing import Sequence, Union

from alembic import op


revision: str = "dd2a6bea7ed5"
down_revision: Union[str, Sequence[str], None] = "5c3273d4d077"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("time_entries") as batch_op:
        batch_op.create_check_constraint(
            "ck_time_entries_minutes_maximum",
            "minutes <= 1440",
        )


def downgrade() -> None:
    with op.batch_alter_table("time_entries") as batch_op:
        batch_op.drop_constraint(
            "ck_time_entries_minutes_maximum",
            type_="check",
        )
