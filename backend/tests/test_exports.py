import csv
from io import StringIO

from app.routes.exports import safe_csv_cell
from tests.test_tasks import (
    create_client,
    create_project,
    create_task,
    register_and_login,
)


def create_entry(client, headers, task_id):
    return client.post(
        "/time-entries",
        headers=headers,
        json={
            "task_id": task_id,
            "minutes": 45,
            "worked_on": "2026-10-28",
        },
    )


def test_export_time_entries_csv_includes_only_current_users_and_sanitizes_formulas(
    client,
):
    headers = register_and_login(client, "csv-owner@example.com")
    client_id = create_client(client, headers, "CSV Owner Client")
    project_id = create_project(client, headers, client_id, "CSV Project")
    task_response = create_task(client, headers, project_id, "=SUM(1,1)")
    assert task_response.status_code == 201, task_response.text

    entry = create_entry(client, headers, task_response.json()["id"])
    assert entry.status_code == 201, entry.text

    other_headers = register_and_login(client, "csv-other@example.com")
    other_client_id = create_client(client, other_headers, "Other User Client")
    other_project_id = create_project(
        client, other_headers, other_client_id, "Other Project"
    )
    other_task = create_task(client, other_headers, other_project_id, "Other Task")
    other_entry = create_entry(client, other_headers, other_task.json()["id"])
    assert other_entry.status_code == 201, other_entry.text

    response = client.get("/export/time-entries.csv", headers=headers)

    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "time-entries.csv" in response.headers["content-disposition"]

    rows = list(csv.reader(StringIO(response.content.decode("utf-8-sig"))))
    assert rows[0] == [
        "Date",
        "Client",
        "Project",
        "Task",
        "Minutes",
        "Billed",
        "Invoice Number",
    ]
    assert len(rows) == 2
    assert rows[1][1] == "CSV Owner Client"
    assert rows[1][3] == "'=SUM(1,1)"
    assert rows[1][4] == "45"
    assert "Other User Client" not in str(rows)


def test_export_time_entries_csv_requires_authentication(client):
    response = client.get("/export/time-entries.csv")
    assert response.status_code == 401


def test_safe_csv_cell_protects_formula_prefixes():
    for value in ("=1+1", "+SUM(A1)", "-1+2", "@SUM(A1)", "  =1+1"):
        assert safe_csv_cell(value) == "'" + value


def test_export_time_entries_csv_shows_invoice_number_and_sanitizes_client(
    client,
):
    headers = register_and_login(client, "csv-invoice@example.com")
    client_id = create_client(client, headers, "-Risky Client")
    project_id = create_project(client, headers, client_id, "CSV Project")
    task = create_task(client, headers, project_id, "Billed task")
    entry = create_entry(client, headers, task.json()["id"])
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

    response = client.get("/export/time-entries.csv", headers=headers)
    rows = list(csv.reader(StringIO(response.content.decode("utf-8-sig"))))

    assert rows[1][1] == "'-Risky Client"
    assert rows[1][5] == "Yes"
    assert rows[1][6] == invoice.json()["invoice_number"]
