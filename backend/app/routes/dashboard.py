from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.client import Client
from app.models.invoice import Invoice
from app.models.project import Project
from app.models.task import Task
from app.models.time_entry import TimeEntry
from app.schemas.dashboard import DashboardResponse, InvoiceTotals
from app.security import get_current_user_id

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
) -> DashboardResponse:
    today = datetime.now(UTC).date()
    month_start = today.replace(day=1)

    if today.month == 12:
        next_month_start = date(today.year + 1, 1, 1)
    else:
        next_month_start = date(today.year, today.month + 1, 1)

    total_clients = (
        db.query(func.count(Client.id))
        .filter(Client.user_id == user_id)
        .scalar()
        or 0
    )

    active_projects = (
        db.query(func.count(Project.id))
        .join(Client, Project.client_id == Client.id)
        .filter(
            Client.user_id == user_id,
            Project.status == "active",
        )
        .scalar()
        or 0
    )

    # Include all logged time; billed only indicates invoice linkage.
    total_minutes = (
        db.query(func.coalesce(func.sum(TimeEntry.minutes), 0))
        .join(Task, TimeEntry.task_id == Task.id)
        .join(Project, Task.project_id == Project.id)
        .join(Client, Project.client_id == Client.id)
        .filter(
            Client.user_id == user_id,
            TimeEntry.worked_on >= month_start,
            TimeEntry.worked_on < next_month_start,
        )
        .scalar()
    )

    unpaid_cents = (
        db.query(func.coalesce(func.sum(Invoice.total_cents), 0))
        .join(Client, Invoice.client_id == Client.id)
        .filter(
            Client.user_id == user_id,
            Invoice.status.in_(["draft", "sent"]),
        )
        .scalar()
    )

    paid_cents = (
        db.query(func.coalesce(func.sum(Invoice.total_cents), 0))
        .join(Client, Invoice.client_id == Client.id)
        .filter(
            Client.user_id == user_id,
            Invoice.status == "paid",
        )
        .scalar()
    )

    overdue_query = (
        db.query(Invoice)
        .join(Client, Invoice.client_id == Client.id)
        .filter(
            Client.user_id == user_id,
            Invoice.status == "sent",
            Invoice.due_date < today,
        )
    )

    overdue_count = overdue_query.with_entities(
        func.count(Invoice.id)
    ).scalar() or 0

    overdue_cents = overdue_query.with_entities(
        func.coalesce(func.sum(Invoice.total_cents), 0)
    ).scalar() or 0

    month_start_utc = datetime.combine(
        month_start,
        datetime.min.time(),
        tzinfo=UTC,
    )
    next_month_start_utc = datetime.combine(
        next_month_start,
        datetime.min.time(),
        tzinfo=UTC,
    )

    income_this_month_cents = (
        db.query(func.coalesce(func.sum(Invoice.total_cents), 0))
        .join(Client, Invoice.client_id == Client.id)
        .filter(
            Client.user_id == user_id,
            Invoice.status == "paid",
            Invoice.paid_at >= month_start_utc,
            Invoice.paid_at < next_month_start_utc,
        )
        .scalar()
        or 0
    )

    return DashboardResponse(
        total_clients=int(total_clients),
        active_projects=int(active_projects),
        total_hours_logged_this_month=round(int(total_minutes) / 60, 2),
        invoice_totals=InvoiceTotals(
            unpaid_cents=int(unpaid_cents),
            paid_cents=int(paid_cents),
            overdue_count=int(overdue_count),
            overdue_cents=int(overdue_cents),
            income_this_month_cents=int(income_this_month_cents),
        ),
    )
