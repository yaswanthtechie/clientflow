
from datetime import UTC, date, datetime, time

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, case, extract, func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.client import Client
from app.models.invoice import Invoice
from app.models.project import Project
from app.models.task import Task
from app.models.time_entry import TimeEntry
from app.schemas.report import (
    MonthlyIncomeResponse,
    ProjectHoursResponse,
)
from app.security import get_current_user_id

router = APIRouter(prefix="/reports", tags=["reports"])


def shift_month(value: date, offset: int) -> date:
    month_index = value.year * 12 + value.month - 1 + offset
    return date(
        month_index // 12,
        month_index % 12 + 1,
        1,
    )


@router.get(
    "/project-hours",
    response_model=list[ProjectHoursResponse],
)
def get_project_hours(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> list[ProjectHoursResponse]:
    if (
        from_date is not None
        and to_date is not None
        and from_date > to_date
    ):
        raise HTTPException(
            status_code=422,
            detail="'from' date cannot be after 'to' date",
        )

    time_entry_conditions = [TimeEntry.task_id == Task.id]

    if from_date is not None:
        time_entry_conditions.append(TimeEntry.worked_on >= from_date)

    if to_date is not None:
        time_entry_conditions.append(TimeEntry.worked_on <= to_date)

    rows = (
        db.query(
            Project.id.label("project_id"),
            Project.name.label("project_name"),
            Client.name.label("client_name"),
            func.coalesce(
                func.sum(TimeEntry.minutes), 0
            ).label("total_minutes"),
            func.coalesce(
                func.sum(
                    case(
                        (TimeEntry.billed.is_(True), TimeEntry.minutes),
                        else_=0,
                    )
                ),
                0,
            ).label("billed_minutes"),
            func.coalesce(
                func.sum(
                    case(
                        (TimeEntry.billed.is_(False), TimeEntry.minutes),
                        else_=0,
                    )
                ),
                0,
            ).label("unbilled_minutes"),
        )
        .join(Client, Project.client_id == Client.id)
        .outerjoin(Task, Task.project_id == Project.id)
        .outerjoin(TimeEntry, and_(*time_entry_conditions))
        .filter(Client.user_id == user_id)
        .group_by(Project.id, Project.name, Client.name)
        .order_by(Project.id)
        .all()
    )

    return [
        ProjectHoursResponse(
            project_id=row.project_id,
            project_name=row.project_name,
            client_name=row.client_name,
            total_minutes=row.total_minutes,
            billed_minutes=row.billed_minutes,
            unbilled_minutes=row.unbilled_minutes,
        )
        for row in rows
    ]


@router.get(
    "/income-by-month",
    response_model=list[MonthlyIncomeResponse],
)
def get_income_by_month(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> list[MonthlyIncomeResponse]:
    current_month = datetime.now(UTC).date().replace(day=1)
    start_month = shift_month(current_month, -11)
    end_month = shift_month(current_month, 1)

    invoiced_rows = (
        db.query(
            extract("year", Invoice.issue_date).label("year"),
            extract("month", Invoice.issue_date).label("month"),
            func.coalesce(
                func.sum(Invoice.total_cents), 0
            ).label("total_cents"),
        )
        .join(Client, Invoice.client_id == Client.id)
        .filter(
            Client.user_id == user_id,
            Invoice.status.in_(["sent", "paid"]),
            Invoice.issue_date >= start_month,
            Invoice.issue_date < end_month,
        )
        .group_by(
            extract("year", Invoice.issue_date),
            extract("month", Invoice.issue_date),
        )
        .all()
    )

    start_datetime = datetime.combine(
        start_month,
        time.min,
        tzinfo=UTC,
    )
    end_datetime = datetime.combine(
        end_month,
        time.min,
        tzinfo=UTC,
    )

    paid_rows = (
        db.query(
            extract("year", Invoice.paid_at).label("year"),
            extract("month", Invoice.paid_at).label("month"),
            func.coalesce(
                func.sum(Invoice.total_cents), 0
            ).label("total_cents"),
        )
        .join(Client, Invoice.client_id == Client.id)
        .filter(
            Client.user_id == user_id,
            Invoice.status == "paid",
            Invoice.paid_at.is_not(None),
            Invoice.paid_at >= start_datetime,
            Invoice.paid_at < end_datetime,
        )
        .group_by(
            extract("year", Invoice.paid_at),
            extract("month", Invoice.paid_at),
        )
        .all()
    )

    invoiced_totals = {
        (int(row.year), int(row.month)): row.total_cents
        for row in invoiced_rows
    }

    paid_totals = {
        (int(row.year), int(row.month)): row.total_cents
        for row in paid_rows
    }

    results = []

    for offset in range(12):
        month_start = shift_month(start_month, offset)
        key = (month_start.year, month_start.month)

        results.append(
            MonthlyIncomeResponse(
                month=month_start.strftime("%Y-%m"),
                invoiced_cents=invoiced_totals.get(key, 0),
                paid_cents=paid_totals.get(key, 0),
            )
        )

    return results
