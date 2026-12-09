import csv
from io import StringIO

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.client import Client
from app.models.invoice import Invoice
from app.models.project import Project
from app.models.task import Task
from app.models.time_entry import TimeEntry
from app.security import get_current_user_id

router = APIRouter(prefix="/export", tags=["exports"])


def safe_csv_cell(value) -> str:
    text = "" if value is None else str(value)
    if text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


@router.get("/time-entries.csv")
def export_time_entries_csv(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Response:
    entries = (
        db.query(TimeEntry, Task, Project, Client, Invoice)
        .join(Task, TimeEntry.task_id == Task.id)
        .join(Project, Task.project_id == Project.id)
        .join(Client, Project.client_id == Client.id)
        .outerjoin(Invoice, TimeEntry.invoice_id == Invoice.id)
        .filter(Client.user_id == user_id)
        .order_by(TimeEntry.worked_on, TimeEntry.id)
        .all()
    )

    output = StringIO(newline="")
    writer = csv.writer(output)

    writer.writerow([
        "Date",
        "Client",
        "Project",
        "Task",
        "Minutes",
        "Billed",
        "Invoice Number",
    ])

    for entry, task, project, client, invoice in entries:
        writer.writerow([
            safe_csv_cell(entry.worked_on.isoformat()),
            safe_csv_cell(client.name),
            safe_csv_cell(project.name),
            safe_csv_cell(task.title),
            safe_csv_cell(entry.minutes),
            safe_csv_cell("Yes" if entry.billed else "No"),
            safe_csv_cell(invoice.invoice_number if invoice else ""),
        ])

    return Response(
        content="\ufeff" + output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                'attachment; filename="time-entries.csv"'
            )
        },
    )
