"""add invoice details and items

Revision ID: 5c3273d4d077
Revises: 17491174a290
Create Date: 2026-12-08 14:43:56.735569
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "5c3273d4d077"
down_revision: Union[str, Sequence[str], None] = "17491174a290"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "invoices",
        sa.Column("issue_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "invoices",
        sa.Column("due_date", sa.Date(), nullable=True),
    )

    op.execute(
        """
        UPDATE invoices
        SET
            issue_date = (created_at AT TIME ZONE 'UTC')::date,
            due_date = (created_at AT TIME ZONE 'UTC')::date + 14
        """
    )

    op.alter_column(
        "invoices",
        "issue_date",
        existing_type=sa.Date(),
        nullable=False,
    )
    op.alter_column(
        "invoices",
        "due_date",
        existing_type=sa.Date(),
        nullable=False,
    )

    op.create_table(
        "invoice_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=False),
        sa.Column("time_entry_id", sa.Integer(), nullable=True),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("unit_rate_cents", sa.Integer(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "minutes > 0",
            name="ck_invoice_items_minutes_positive",
        ),
        sa.CheckConstraint(
            "unit_rate_cents >= 0",
            name="ck_invoice_items_rate_nonnegative",
        ),
        sa.CheckConstraint(
            "amount_cents >= 0",
            name="ck_invoice_items_amount_nonnegative",
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["invoices.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["time_entry_id"],
            ["time_entries.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        op.f("ix_invoice_items_id"),
        "invoice_items",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_invoice_items_invoice_id"),
        "invoice_items",
        ["invoice_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_invoice_items_time_entry_id"),
        "invoice_items",
        ["time_entry_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_invoice_items_time_entry_id"),
        table_name="invoice_items",
    )
    op.drop_index(
        op.f("ix_invoice_items_invoice_id"),
        table_name="invoice_items",
    )
    op.drop_index(
        op.f("ix_invoice_items_id"),
        table_name="invoice_items",
    )
    op.drop_table("invoice_items")

    op.drop_column("invoices", "due_date")
    op.drop_column("invoices", "issue_date")
