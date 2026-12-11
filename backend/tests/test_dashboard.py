from datetime import UTC, datetime, timedelta

from conftest import TestingSessionLocal

from app.models.invoice import Invoice
from tests.test_tasks import (
    create_client,
    create_project,
    create_task,
    register_and_login,
)


def create_dashboard_invoice(client, headers, client_id, task_id, minutes, status_value):
    entry = client.post(
        "/time-entries",
        headers=headers,
        json={
            "task_id": task_id,
            "minutes": minutes,
            "worked_on": datetime.now(UTC).date().isoformat(),
        },
    )
    assert entry.status_code == 201, entry.text

    invoice = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert invoice.status_code == 201, invoice.text

    if status_value in ("sent", "paid"):
        updated = client.patch(
            f"/invoices/{invoice.json()['id']}/status",
            headers=headers,
            json={"status": "sent"},
        )
        assert updated.status_code == 200, updated.text

    if status_value == "paid":
        updated = client.patch(
            f"/invoices/{invoice.json()['id']}/status",
            headers=headers,
            json={"status": "paid"},
        )
        assert updated.status_code == 200, updated.text

    return invoice.json()


def test_dashboard_requires_authentication(client):
    response = client.get("/dashboard")
    assert response.status_code == 401


def test_dashboard_calculations_and_user_isolation(client):
    owner = register_and_login(client, "dashboard-owner@example.com")
    other_user = register_and_login(client, "dashboard-other@example.com")

    # Owner's client and projects.
    owner_client_id = create_client(client, owner, "Owner Client")
    active_project_id = create_project(
        client, owner, owner_client_id, "Active Project"
    )
    archived_project_id = create_project(
        client, owner, owner_client_id, "Archived Project"
    )

    archived = client.patch(
        f"/projects/{archived_project_id}",
        headers=owner,
        json={"status": "archived"},
    )
    assert archived.status_code == 200, archived.text

    owner_task = create_task(client, owner, active_project_id)
    assert owner_task.status_code == 201, owner_task.text
    owner_task_id = owner_task.json()["id"]

    # Current-month entries and invoices.
    create_dashboard_invoice(
        client, owner, owner_client_id, owner_task_id, 60, "draft"
    )
    create_dashboard_invoice(
        client, owner, owner_client_id, owner_task_id, 120, "sent"
    )
    create_dashboard_invoice(
        client, owner, owner_client_id, owner_task_id, 180, "paid"
    )

    # Previous-month time must not be included.
    today = datetime.now(UTC).date()
    previous_month = today.replace(day=1) - timedelta(days=1)
    previous_entry = client.post(
        "/time-entries",
        headers=owner,
        json={
            "task_id": owner_task_id,
            "minutes": 600,
            "worked_on": previous_month.isoformat(),
        },
    )
    assert previous_entry.status_code == 201, previous_entry.text

    # Another user's client, project, time entry and paid invoice.
    other_client_id = create_client(client, other_user, "Other Client")
    other_project_id = create_project(
        client, other_user, other_client_id, "Other Project"
    )
    other_task = create_task(client, other_user, other_project_id)
    assert other_task.status_code == 201, other_task.text

    create_dashboard_invoice(
        client,
        other_user,
        other_client_id,
        other_task.json()["id"],
        240,
        "paid",
    )

    response = client.get("/dashboard", headers=owner)
    assert response.status_code == 200, response.text

    data = response.json()

    assert data["total_clients"] == 1
    assert data["active_projects"] == 1
    assert data["total_hours_logged_this_month"] == 6.0
    assert data["invoice_totals"]["unpaid_cents"] == 15000
    assert data["invoice_totals"]["paid_cents"] == 15000

    assert isinstance(data["invoice_totals"]["unpaid_cents"], int)
    assert isinstance(data["invoice_totals"]["paid_cents"], int)



def set_dashboard_invoice_dates(
    invoice_id, issue_date, due_date, paid_at=None
):
    db = TestingSessionLocal()
    try:
        invoice = db.query(Invoice).filter(Invoice.id == invoice_id).one()
        invoice.issue_date = issue_date
        invoice.due_date = due_date
        if paid_at is not None:
            invoice.paid_at = paid_at
        db.commit()
    finally:
        db.close()


def test_dashboard_overdue_and_monthly_income_metrics(client):
    owner = register_and_login(client, "dashboard-metrics-owner@example.com")
    other_user = register_and_login(client, "dashboard-metrics-other@example.com")

    owner_client_id = create_client(client, owner, "Metrics Owner Client")
    owner_project_id = create_project(
        client, owner, owner_client_id, "Metrics Owner Project"
    )
    owner_task = create_task(client, owner, owner_project_id)
    assert owner_task.status_code == 201, owner_task.text
    owner_task_id = owner_task.json()["id"]

    today = datetime.now(UTC).date()
    month_start = today.replace(day=1)
    previous_month = month_start - timedelta(days=1)
    yesterday = today - timedelta(days=1)
    tomorrow = today + timedelta(days=1)

    # A sent invoice past its due date must be overdue.
    overdue_sent = create_dashboard_invoice(
        client, owner, owner_client_id, owner_task_id, 60, "sent"
    )
    set_dashboard_invoice_dates(
        overdue_sent["id"], month_start, yesterday
    )

    # Draft and paid invoices must never be counted as overdue.
    overdue_draft = create_dashboard_invoice(
        client, owner, owner_client_id, owner_task_id, 60, "draft"
    )
    set_dashboard_invoice_dates(
        overdue_draft["id"], month_start, yesterday
    )

    overdue_paid = create_dashboard_invoice(
        client, owner, owner_client_id, owner_task_id, 60, "paid"
    )
    set_dashboard_invoice_dates(
        overdue_paid["id"],
        previous_month,
        yesterday,
        datetime.combine(
            previous_month,
            datetime.min.time(),
            tzinfo=UTC,
        ),
    )

    # Due today and tomorrow are not overdue.
    due_today = create_dashboard_invoice(
        client, owner, owner_client_id, owner_task_id, 60, "sent"
    )
    set_dashboard_invoice_dates(
        due_today["id"], month_start, today
    )

    due_tomorrow = create_dashboard_invoice(
        client, owner, owner_client_id, owner_task_id, 60, "sent"
    )
    set_dashboard_invoice_dates(
        due_tomorrow["id"], month_start, tomorrow
    )

    # Only invoices paid this month count as monthly income.
    paid_this_month = create_dashboard_invoice(
        client, owner, owner_client_id, owner_task_id, 60, "paid"
    )
    set_dashboard_invoice_dates(
        paid_this_month["id"],
        month_start,
        tomorrow,
        datetime.combine(
            month_start,
            datetime.min.time(),
            tzinfo=UTC,
        ),
    )

    paid_last_month = create_dashboard_invoice(
        client, owner, owner_client_id, owner_task_id, 60, "paid"
    )
    set_dashboard_invoice_dates(
        paid_last_month["id"],
        previous_month,
        tomorrow,
        datetime.combine(
            previous_month,
            datetime.min.time(),
            tzinfo=UTC,
        ),
    )

    # Historical paid invoices with unknown payment dates must not
    # be included in this month's income.
    historical_paid = create_dashboard_invoice(
        client, owner, owner_client_id, owner_task_id, 60, "paid"
    )
    db = TestingSessionLocal()
    try:
        invoice = (
            db.query(Invoice)
            .filter(Invoice.id == historical_paid["id"])
            .one()
        )
        invoice.paid_at = None
        db.commit()
    finally:
        db.close()

    sent_this_month = create_dashboard_invoice(
        client, owner, owner_client_id, owner_task_id, 60, "sent"
    )
    set_dashboard_invoice_dates(
        sent_this_month["id"], month_start, tomorrow
    )

    # Another user's overdue invoice must not affect the owner's metrics.
    other_client_id = create_client(client, other_user, "Metrics Other Client")
    other_project_id = create_project(
        client, other_user, other_client_id, "Metrics Other Project"
    )
    other_task = create_task(client, other_user, other_project_id)
    assert other_task.status_code == 201, other_task.text

    other_overdue = create_dashboard_invoice(
        client,
        other_user,
        other_client_id,
        other_task.json()["id"],
        60,
        "sent",
    )
    set_dashboard_invoice_dates(
        other_overdue["id"], month_start, yesterday
    )

    # Another user's payment this month must not count either.
    other_paid = create_dashboard_invoice(
        client,
        other_user,
        other_client_id,
        other_task.json()["id"],
        60,
        "paid",
    )
    set_dashboard_invoice_dates(
        other_paid["id"],
        month_start,
        tomorrow,
        datetime.combine(
            month_start,
            datetime.min.time(),
            tzinfo=UTC,
        ),
    )

    response = client.get("/dashboard", headers=owner)
    assert response.status_code == 200, response.text

    invoice_totals = response.json()["invoice_totals"]
    assert invoice_totals["overdue_count"] == 1
    assert invoice_totals["overdue_cents"] == 5000
    assert invoice_totals["income_this_month_cents"] == 5000

def test_dashboard_for_new_user_returns_zeros(client):
    headers = register_and_login(client, "dashboard-empty@example.com")

    response = client.get("/dashboard", headers=headers)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "total_clients": 0,
        "active_projects": 0,
        "total_hours_logged_this_month": 0.0,
        "invoice_totals": {
                "unpaid_cents": 0,
                "paid_cents": 0,
                "overdue_count": 0,
                "overdue_cents": 0,
                "income_this_month_cents": 0,
            },
    }
