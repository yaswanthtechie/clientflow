from datetime import UTC, date, datetime, timedelta

from conftest import TestingSessionLocal

from app.models.invoice import Invoice
from app.routes.reports import shift_month
from tests.test_invoices import create_time_entry
from tests.test_tasks import (
    create_client,
    create_project,
    create_task,
    register_and_login,
)


def create_entry_on_date(client, headers, task_id, minutes, worked_on):
    return client.post(
        "/time-entries",
        headers=headers,
        json={
            "task_id": task_id,
            "minutes": minutes,
            "worked_on": worked_on,
        },
    )


def test_project_hours_returns_total_billed_and_unbilled(client):
    headers = register_and_login(client, "reports-hours@example.com")
    client_id = create_client(client, headers)
    project_id = create_project(client, headers, client_id)

    task = create_task(client, headers, project_id)
    assert task.status_code == 201, task.text
    task_id = task.json()["id"]

    billed_entry = create_time_entry(client, headers, task_id, 60)
    unbilled_entry = create_time_entry(client, headers, task_id, 90)

    assert billed_entry.status_code == 201, billed_entry.text
    assert unbilled_entry.status_code == 201, unbilled_entry.text

    invoice = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [billed_entry.json()["id"]],
        },
    )
    assert invoice.status_code == 201, invoice.text

    response = client.get("/reports/project-hours", headers=headers)

    assert response.status_code == 200, response.text
    project = next(item for item in response.json() if item["project_id"] == project_id)

    assert project["project_name"] == "Task Test Project"
    assert project["client_name"] == "Task Test Client"
    assert project["total_minutes"] == 150
    assert project["billed_minutes"] == 60
    assert project["unbilled_minutes"] == 90


def test_project_hours_date_range_is_inclusive(client):
    headers = register_and_login(client, "reports-date-range@example.com")
    client_id = create_client(client, headers)
    project_id = create_project(client, headers, client_id)

    task = create_task(client, headers, project_id)
    assert task.status_code == 201, task.text
    task_id = task.json()["id"]

    dates_and_minutes = [
        ("2026-10-27", 30),
        ("2026-10-28", 60),
        ("2026-10-29", 90),
    ]

    for worked_on, minutes in dates_and_minutes:
        entry = create_entry_on_date(client, headers, task_id, minutes, worked_on)
        assert entry.status_code == 201, entry.text

    response = client.get(
        "/reports/project-hours",
        headers=headers,
        params={"from": "2026-10-28", "to": "2026-10-29"},
    )

    assert response.status_code == 200, response.text
    project = response.json()[0]

    assert project["project_id"] == project_id
    assert project["total_minutes"] == 150


def test_project_hours_includes_projects_without_time_entries(client):
    headers = register_and_login(client, "reports-empty-project@example.com")
    client_id = create_client(client, headers)
    project_id = create_project(client, headers, client_id)

    response = client.get("/reports/project-hours", headers=headers)

    assert response.status_code == 200, response.text
    project = next(item for item in response.json() if item["project_id"] == project_id)

    assert project["total_minutes"] == 0
    assert project["billed_minutes"] == 0
    assert project["unbilled_minutes"] == 0


def test_project_hours_only_returns_current_users_projects(client):
    owner = register_and_login(client, "reports-owner@example.com")
    visitor = register_and_login(client, "reports-visitor@example.com")

    client_id = create_client(client, owner, "Private Client")
    project_id = create_project(client, owner, client_id, "Private Project")

    response = client.get("/reports/project-hours", headers=visitor)

    assert response.status_code == 200, response.text
    assert all(item["project_id"] != project_id for item in response.json())


def test_project_hours_rejects_invalid_date_range(client):
    headers = register_and_login(client, "reports-invalid-range@example.com")

    response = client.get(
        "/reports/project-hours",
        headers=headers,
        params={"from": "2026-10-29", "to": "2026-10-28"},
    )

    assert response.status_code == 422


def create_report_invoice(client, headers, client_id, label):
    project_id = create_project(client, headers, client_id, label)
    task = create_task(client, headers, project_id, f"{label} Task")
    assert task.status_code == 201, task.text

    entry = create_time_entry(client, headers, task.json()["id"], 60)
    assert entry.status_code == 201, entry.text

    response = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def update_report_invoice(invoice_id, **values):
    with TestingSessionLocal() as db:
        invoice = db.get(Invoice, invoice_id)
        assert invoice is not None

        for field, value in values.items():
            setattr(invoice, field, value)

        db.commit()


def test_income_by_month_returns_last_twelve_months(client):
    headers = register_and_login(client, "reports-months@example.com")

    response = client.get("/reports/income-by-month", headers=headers)

    assert response.status_code == 200, response.text
    months = response.json()

    current_month = datetime.now(UTC).date().replace(day=1)
    expected_months = [
        shift_month(current_month, offset - 11).strftime("%Y-%m")
        for offset in range(12)
    ]

    assert len(months) == 12
    assert [item["month"] for item in months] == expected_months
    assert all(item["invoiced_cents"] == 0 for item in months)
    assert all(item["paid_cents"] == 0 for item in months)


def test_income_by_month_groups_invoices_and_paid_dates(client):
    headers = register_and_login(client, "reports-income@example.com")
    client_id = create_client(client, headers)

    current_month = datetime.now(UTC).date().replace(day=1)
    previous_month = shift_month(current_month, -1)
    older_month = shift_month(current_month, -12)

    sent_invoice = create_report_invoice(client, headers, client_id, "Sent Income")
    paid_invoice = create_report_invoice(client, headers, client_id, "Paid Income")
    legacy_invoice = create_report_invoice(
        client, headers, client_id, "Legacy Paid Income"
    )
    old_invoice = create_report_invoice(client, headers, client_id, "Old Income")

    update_report_invoice(
        sent_invoice,
        status="sent",
        issue_date=previous_month,
        total_cents=12000,
    )
    update_report_invoice(
        paid_invoice,
        status="paid",
        issue_date=previous_month,
        paid_at=datetime.combine(current_month, datetime.min.time(), tzinfo=UTC),
        total_cents=8000,
    )
    update_report_invoice(
        legacy_invoice,
        status="paid",
        issue_date=current_month,
        paid_at=None,
        total_cents=6000,
    )
    update_report_invoice(
        old_invoice,
        status="sent",
        issue_date=older_month,
        total_cents=4000,
    )

    response = client.get("/reports/income-by-month", headers=headers)

    assert response.status_code == 200, response.text
    rows = {item["month"]: item for item in response.json()}

    assert rows[previous_month.strftime("%Y-%m")]["invoiced_cents"] == 20000
    assert rows[previous_month.strftime("%Y-%m")]["paid_cents"] == 0

    assert rows[current_month.strftime("%Y-%m")]["invoiced_cents"] == 6000
    assert rows[current_month.strftime("%Y-%m")]["paid_cents"] == 8000

    assert older_month.strftime("%Y-%m") not in rows


def test_overdue_invoice_filter_only_returns_sent_past_due(client):
    headers = register_and_login(client, "reports-overdue@example.com")
    client_id = create_client(client, headers)

    today = datetime.now(UTC).date()
    yesterday = today - timedelta(days=1)

    draft_past_due = create_report_invoice(client, headers, client_id, "Draft Past Due")
    sent_past_due = create_report_invoice(client, headers, client_id, "Sent Past Due")
    sent_due_today = create_report_invoice(client, headers, client_id, "Sent Due Today")
    paid_past_due = create_report_invoice(client, headers, client_id, "Paid Past Due")

    update_report_invoice(draft_past_due, status="draft", due_date=yesterday)
    update_report_invoice(sent_past_due, status="sent", due_date=yesterday)
    update_report_invoice(sent_due_today, status="sent", due_date=today)
    update_report_invoice(paid_past_due, status="paid", due_date=yesterday)

    response = client.get(
        "/invoices",
        headers=headers,
        params={"overdue": "true"},
    )

    assert response.status_code == 200, response.text
    returned_ids = {item["id"] for item in response.json()}

    assert returned_ids == {sent_past_due}


def test_overdue_filter_is_scoped_to_current_user(client):
    owner = register_and_login(client, "reports-overdue-owner@example.com")
    visitor = register_and_login(client, "reports-overdue-visitor@example.com")

    client_id = create_client(client, owner)
    invoice_id = create_report_invoice(client, owner, client_id, "Private Overdue")

    update_report_invoice(
        invoice_id,
        status="sent",
        due_date=datetime.now(UTC).date() - timedelta(days=1),
    )

    response = client.get(
        "/invoices",
        headers=visitor,
        params={"overdue": "true"},
    )

    assert response.status_code == 200, response.text
    assert all(item["id"] != invoice_id for item in response.json())


def test_project_hours_date_range_without_entries_keeps_project(client):
    headers = register_and_login(client, "reports-empty-range@example.com")
    client_id = create_client(client, headers)
    project_id = create_project(client, headers, client_id)

    task = create_task(client, headers, project_id)
    assert task.status_code == 201, task.text

    entry = create_entry_on_date(client, headers, task.json()["id"], 60, "2026-10-27")
    assert entry.status_code == 201, entry.text

    response = client.get(
        "/reports/project-hours",
        headers=headers,
        params={"from": "2026-11-01", "to": "2026-11-30"},
    )

    assert response.status_code == 200, response.text
    project = next(item for item in response.json() if item["project_id"] == project_id)

    assert project["total_minutes"] == 0
    assert project["billed_minutes"] == 0
    assert project["unbilled_minutes"] == 0


def test_income_by_month_is_scoped_to_current_user(client):
    owner = register_and_login(client, "reports-income-owner@example.com")
    visitor = register_and_login(client, "reports-income-visitor@example.com")

    current_month = datetime.now(UTC).date().replace(day=1)
    paid_at = datetime.combine(current_month, datetime.min.time(), tzinfo=UTC)

    visitor_client_id = create_client(client, visitor)
    visitor_sent = create_report_invoice(
        client, visitor, visitor_client_id, "Visitor Sent"
    )
    visitor_paid = create_report_invoice(
        client, visitor, visitor_client_id, "Visitor Paid"
    )
    update_report_invoice(
        visitor_sent,
        status="sent",
        issue_date=current_month,
        total_cents=7000,
    )
    update_report_invoice(
        visitor_paid,
        status="paid",
        issue_date=current_month,
        paid_at=paid_at,
        total_cents=9000,
    )

    response = client.get("/reports/income-by-month", headers=owner)

    assert response.status_code == 200, response.text
    assert all(item["invoiced_cents"] == 0 for item in response.json())
    assert all(item["paid_cents"] == 0 for item in response.json())

    response = client.get("/reports/income-by-month", headers=visitor)

    assert response.status_code == 200, response.text
    current = response.json()[-1]
    assert current["invoiced_cents"] == 16000
    assert current["paid_cents"] == 9000


def test_shift_month_crosses_year_boundaries():
    assert shift_month(date(2027, 2, 1), -11) == date(2026, 3, 1)
    assert shift_month(date(2026, 1, 1), -1) == date(2025, 12, 1)
    assert shift_month(date(2026, 12, 1), 1) == date(2027, 1, 1)


def test_income_by_month_across_a_year_boundary(client, monkeypatch):
    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2027, 2, 15, 12, 0, tzinfo=UTC)

    monkeypatch.setattr("app.routes.reports.datetime", FrozenDatetime)

    headers = register_and_login(client, "reports-year@example.com")
    client_id = create_client(client, headers)

    invoice_id = create_report_invoice(client, headers, client_id, "Year Boundary")
    update_report_invoice(
        invoice_id,
        status="paid",
        issue_date=date(2026, 12, 31),
        paid_at=datetime(2027, 1, 1, 0, 0, tzinfo=UTC),
        total_cents=5000,
    )

    response = client.get("/reports/income-by-month", headers=headers)

    assert response.status_code == 200, response.text
    rows = response.json()

    assert rows[0]["month"] == "2026-03"
    assert rows[-1]["month"] == "2027-02"
    assert len(rows) == 12

    by_month = {item["month"]: item for item in rows}
    assert by_month["2026-12"]["invoiced_cents"] == 5000
    assert by_month["2026-12"]["paid_cents"] == 0
    assert by_month["2027-01"]["invoiced_cents"] == 0
    assert by_month["2027-01"]["paid_cents"] == 5000
