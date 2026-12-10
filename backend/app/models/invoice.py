from datetime import UTC, date, datetime
from typing import Literal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.invoice_item import InvoiceItem


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'sent', 'paid')",
            name="ck_invoices_status",
        ),
        CheckConstraint(
            "total_cents >= 0",
            name="ck_invoices_total_nonnegative",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    client_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("clients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    total_cents: Mapped[int] = mapped_column(Integer, nullable=False)

    status: Mapped[Literal["draft", "sent", "paid"]] = mapped_column(
        String(20),
        nullable=False,
        default="draft",
        server_default="draft",
    )

    issue_date: Mapped[date] = mapped_column(Date, nullable=False)

    due_date: Mapped[date] = mapped_column(Date, nullable=False)

    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    items: Mapped[list["InvoiceItem"]] = relationship(
        "InvoiceItem",
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="InvoiceItem.id",
    )

    @property
    def invoice_number(self) -> str:
        return f"INV-{self.id:04d}"

    @property
    def is_overdue(self) -> bool:
        today = datetime.now(UTC).date()
        return self.status == "sent" and self.due_date < today
