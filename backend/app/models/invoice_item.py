from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class InvoiceItem(Base):
    __tablename__ = "invoice_items"
    __table_args__ = (
        CheckConstraint(
            "minutes > 0",
            name="ck_invoice_items_minutes_positive",
        ),
        CheckConstraint(
            "unit_rate_cents >= 0",
            name="ck_invoice_items_rate_nonnegative",
        ),
        CheckConstraint(
            "amount_cents >= 0",
            name="ck_invoice_items_amount_nonnegative",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    invoice_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    time_entry_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("time_entries.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    description: Mapped[str] = mapped_column(String(500), nullable=False)

    minutes: Mapped[int] = mapped_column(Integer, nullable=False)

    unit_rate_cents: Mapped[int] = mapped_column(Integer, nullable=False)

    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)

    invoice = relationship("Invoice", back_populates="items")
