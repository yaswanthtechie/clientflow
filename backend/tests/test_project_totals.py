from datetime import datetime, timezone

from tests.test_tasks import (
    create_client,
    create_project,
    create_task,
    register_and_login,
)


def test_end_to_end_project_totals_and_paid_invoice(client):
    headers = register_and_login(client, "project-totals-e2e@example.com")

    # Create client, project and task.
    client_id = create_client(client, headers, "E2E Client")
    project_id = create_project(client, headers, client_id, "E2E Project")

    task = create_task(client, headers, project_id, "E2E Task")
    assert task.status_code == 201, task.text
    task_id = task.json()["id"]

    # Create a time entry for the current UTC date.
    entry = client.post(
        "/time-entries",
        headers=headers,
        json={
            "task_id": task_id,
            "minutes": 120,
            "worked_on": datetime.now(timezone.utc).date().isoformat(),
        },
    )
    assert entry.status_code == 201, entry.text

    # Verify project totals before invoicing.
    before_invoice = client.get(
        f"/projects/{project_id}",
        headers=headers,
    )
    assert before_invoice.status_code == 200, before_invoice.text
    assert before_invoice.json()["total_minutes"] == 120
    assert before_invoice.json()["billed_minutes"] == 0
    assert before_invoice.json()["unbilled_minutes"] == 120

    # Create invoice.
    invoice_response = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert invoice_response.status_code == 201, invoice_response.text
    invoice_id = invoice_response.json()["id"]
    assert invoice_response.json()["status"] == "draft"

    # Mark invoice as sent.
    sent = client.patch(
        f"/invoices/{invoice_id}/status",
        headers=headers,
        json={"status": "sent"},
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["status"] == "sent"

    # Mark invoice as paid.
    paid = client.patch(
        f"/invoices/{invoice_id}/status",
        headers=headers,
        json={"status": "paid"},
    )
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "paid"

    # Verify project totals after invoicing.
    after_invoice = client.get(
        f"/projects/{project_id}",
        headers=headers,
    )
    assert after_invoice.status_code == 200, after_invoice.text
    assert after_invoice.json()["total_minutes"] == 120
    assert after_invoice.json()["billed_minutes"] == 120
    assert after_invoice.json()["unbilled_minutes"] == 0

    # Verify dashboard totals.
    dashboard = client.get("/dashboard", headers=headers)
    assert dashboard.status_code == 200, dashboard.text
    dashboard_data = dashboard.json()

    assert dashboard_data["total_clients"] == 1
    assert dashboard_data["active_projects"] == 1
    assert dashboard_data["total_hours_logged_this_month"] == 2.0
    assert dashboard_data["invoice_totals"]["unpaid_cents"] == 0
    assert dashboard_data["invoice_totals"]["paid_cents"] > 0
