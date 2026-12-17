from datetime import UTC, datetime, timedelta
from io import BytesIO
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Response, status
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.client import Client
from app.models.invoice import Invoice
from app.models.invoice_item import InvoiceItem
from app.models.project import Project
from app.models.task import Task
from app.models.time_entry import TimeEntry
from app.schemas.client import MAX_INTEGER_CENTS
from app.schemas.invoice import (
    InvoiceCreate,
    InvoiceResponse,
    InvoiceStatusUpdate,
)
from app.security import get_current_user_id

router = APIRouter(prefix="/invoices", tags=["invoices"])


def get_owned_client(client_id: int, user_id: int, db: Session) -> Client:
    client = (
        db.query(Client)
        .filter(Client.id == client_id, Client.user_id == user_id)
        .first()
    )
    if client is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return client


def get_owned_invoice(
    invoice_id: int,
    user_id: int,
    db: Session,
) -> Invoice:
    invoice = (
        db.query(Invoice)
        .join(Client, Invoice.client_id == Client.id)
        .filter(Invoice.id == invoice_id, Client.user_id == user_id)
        .first()
    )
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return invoice


def get_owned_time_entries(
    entry_ids: list[int],
    client_id: int,
    user_id: int,
    db: Session,
) -> list[TimeEntry]:
    entries = (
        db.query(TimeEntry)
        .join(Task, TimeEntry.task_id == Task.id)
        .join(Project, Task.project_id == Project.id)
        .join(Client, Project.client_id == Client.id)
        .filter(
            TimeEntry.id.in_(entry_ids),
            Client.id == client_id,
            Client.user_id == user_id,
        )
        .all()
    )

    if len(entries) != len(entry_ids):
        raise HTTPException(
            status_code=404,
            detail="One or more time entries not found for this client",
        )

    return entries


@router.post(
    "",
    response_model=InvoiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_invoice(
    payload: InvoiceCreate,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Invoice:
    client = get_owned_client(payload.client_id, user_id, db)

    entries = get_owned_time_entries(
        payload.time_entry_ids,
        client.id,
        user_id,
        db,
    )

    if any(entry.billed or entry.invoice_id is not None for entry in entries):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="One or more time entries are already invoiced",
        )

    tasks = {
        task.id: task.title
        for task in db.query(Task)
        .filter(Task.id.in_([entry.task_id for entry in entries]))
        .all()
    }

    item_data = []
    for entry in entries:
        amount_cents = (entry.minutes * client.hourly_rate_cents + 30) // 60

        item_data.append(
            {
                "time_entry_id": entry.id,
                "description": (
                    f"{tasks[entry.task_id]} - {entry.worked_on.isoformat()}"
                ),
                "minutes": entry.minutes,
                "unit_rate_cents": client.hourly_rate_cents,
                "amount_cents": amount_cents,
            }
        )

    total_cents = sum(item["amount_cents"] for item in item_data)

    if total_cents > MAX_INTEGER_CENTS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invoice total exceeds the maximum supported amount",
        )

    issue_date = datetime.now(UTC).date()
    due_date = issue_date + timedelta(days=14)

    invoice = Invoice(
        client_id=client.id,
        total_cents=total_cents,
        status="draft",
        issue_date=issue_date,
        due_date=due_date,
    )

    db.add(invoice)
    db.flush()

    for item in item_data:
        db.add(
            InvoiceItem(
                invoice_id=invoice.id,
                **item,
            )
        )

    for entry in entries:
        entry.invoice_id = invoice.id
        entry.billed = True

    db.commit()
    db.refresh(invoice)

    return invoice


@router.get("", response_model=list[InvoiceResponse])
def list_invoices(
    client_id: int | None = None,
    overdue: bool = False,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> list[Invoice]:
    query = (
        db.query(Invoice)
        .join(Client, Invoice.client_id == Client.id)
        .filter(Client.user_id == user_id)
    )

    if client_id is not None:
        get_owned_client(client_id, user_id, db)
        query = query.filter(Invoice.client_id == client_id)

    if overdue:
        query = query.filter(
            Invoice.status == "sent",
            Invoice.due_date < datetime.now(UTC).date(),
        )

    return query.order_by(Invoice.id).all()


@router.get("/{invoice_id}", response_model=InvoiceResponse)
def retrieve_invoice(
    invoice_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Invoice:
    return get_owned_invoice(invoice_id, user_id, db)


@router.patch("/{invoice_id}/status", response_model=InvoiceResponse)
def update_invoice_status(
    invoice_id: int,
    payload: InvoiceStatusUpdate,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Invoice:
    invoice = get_owned_invoice(invoice_id, user_id, db)

    if payload.status == invoice.status:
        return invoice

    allowed_transitions = {
        "draft": {"sent"},
        "sent": {"draft", "paid"},
        "paid": set(),
    }

    if payload.status not in allowed_transitions[invoice.status]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot change invoice status from "
                f"'{invoice.status}' to '{payload.status}'"
            ),
        )

    invoice.status = payload.status

    if payload.status == "paid":
        invoice.paid_at = datetime.now(UTC)

    db.commit()
    db.refresh(invoice)

    return invoice


@router.delete("/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invoice(
    invoice_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Response:
    invoice = get_owned_invoice(invoice_id, user_id, db)

    if invoice.status == "paid":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Paid invoices cannot be deleted",
        )

    entries = db.query(TimeEntry).filter(TimeEntry.invoice_id == invoice.id).all()

    for entry in entries:
        entry.invoice_id = None
        entry.billed = False

    db.delete(invoice)
    db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{invoice_id}/pdf")
def download_invoice_pdf(
    invoice_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Response:
    invoice = get_owned_invoice(invoice_id, user_id, db)
    client = db.get(Client, invoice.client_id)

    if client is None:
        raise HTTPException(status_code=404, detail="Client not found")

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )

    styles = getSampleStyleSheet()
    story = []

    def money(cents: int) -> str:
        return f"INR {cents / 100:,.2f}"

    story.append(Paragraph("INVOICE", styles["Title"]))
    story.append(Spacer(1, 8 * mm))
    story.append(
        Paragraph(
            f"<b>Invoice:</b> {escape(invoice.invoice_number)}",
            styles["Normal"],
        )
    )
    story.append(
        Paragraph(
            f"<b>Client:</b> {escape(client.name)}",
            styles["Normal"],
        )
    )
    story.append(
        Paragraph(
            f"<b>Email:</b> {escape(client.email or 'N/A')}",
            styles["Normal"],
        )
    )
    story.append(
        Paragraph(
            f"<b>Issue date:</b> {invoice.issue_date.isoformat()}",
            styles["Normal"],
        )
    )
    story.append(
        Paragraph(
            f"<b>Due date:</b> {invoice.due_date.isoformat()}",
            styles["Normal"],
        )
    )
    story.append(
        Paragraph(
            f"<b>Status:</b> {escape(invoice.status.title())}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 8 * mm))

    table_data = [
        [
            "Description",
            "Time",
            "Rate",
            "Amount",
        ]
    ]

    if invoice.items:
        for item in invoice.items:
            table_data.append(
                [
                    Paragraph(escape(item.description), styles["BodyText"]),
                    f"{item.minutes} min",
                    money(item.unit_rate_cents) + "/hr",
                    money(item.amount_cents),
                ]
            )
    else:
        table_data.append(
            [
                Paragraph("Billed time", styles["BodyText"]),
                "-",
                "-",
                money(invoice.total_cents),
            ]
        )

    table = Table(
        table_data,
        colWidths=[82 * mm, 24 * mm, 32 * mm, 34 * mm],
        repeatRows=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243447")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D5DCE3")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ("PADDING", (0, 0), (-1, -1), 7),
                ("BACKGROUND", (0, 1), (-1, -1), colors.whitesmoke),
            ]
        )
    )

    story.append(table)
    story.append(Spacer(1, 8 * mm))
    story.append(
        Paragraph(
            f"<b>Total: {money(invoice.total_cents)}</b>",
            styles["Heading2"],
        )
    )

    document.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{invoice.invoice_number}.pdf"'
            )
        },
    )
