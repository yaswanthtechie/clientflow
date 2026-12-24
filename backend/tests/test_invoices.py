from io import BytesIO

from app.models.time_entry import TimeEntry
from conftest import TestingSessionLocal
from pypdf import PdfReader
from tests.test_tasks import (
    create_client,
    create_project,
    create_task,
    register_and_login,
)


def create_time_entry(client, headers, task_id, minutes=60):
    return client.post(
        "/time-entries",
        headers=headers,
        json={
            "task_id": task_id,
            "minutes": minutes,
            "worked_on": "2026-10-28",
        },
    )


def create_invoice_context(client, headers):
    client_id = create_client(client, headers, "Invoice Test Client")
    project_id = create_project(client, headers, client_id, "Invoice Test Project")
    task_response = create_task(client, headers, project_id, "Prepare invoice report")
    assert task_response.status_code == 201, task_response.text

    return client_id, task_response.json()["id"]


def test_create_invoice_calculates_total_and_bills_entries(client):
    headers = register_and_login(client, "invoice-create@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry_one = create_time_entry(client, headers, task_id, 60)
    entry_two = create_time_entry(client, headers, task_id, 30)

    assert entry_one.status_code == 201, entry_one.text
    assert entry_two.status_code == 201, entry_two.text

    entry_ids = [entry_one.json()["id"], entry_two.json()["id"]]

    response = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": entry_ids,
        },
    )

    assert response.status_code == 201, response.text

    invoice = response.json()
    assert invoice["client_id"] == client_id
    assert invoice["total_cents"] == 7500
    assert invoice["status"] == "draft"
    assert "created_at" in invoice

    db = TestingSessionLocal()
    try:
        for entry_id in entry_ids:
            entry = db.get(TimeEntry, entry_id)
            assert entry is not None
            assert entry.billed is True
            assert entry.invoice_id == invoice["id"]
    finally:
        db.close()


def test_list_and_retrieve_invoices(client):
    headers = register_and_login(client, "invoice-list@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry = create_time_entry(client, headers, task_id)
    assert entry.status_code == 201, entry.text

    created = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert created.status_code == 201, created.text
    invoice_id = created.json()["id"]

    listed = client.get("/invoices", headers=headers)
    assert listed.status_code == 200, listed.text
    assert any(item["id"] == invoice_id for item in listed.json())

    filtered = client.get(
        "/invoices",
        headers=headers,
        params={"client_id": client_id},
    )
    assert filtered.status_code == 200, filtered.text
    assert any(item["id"] == invoice_id for item in filtered.json())

    retrieved = client.get(
        f"/invoices/{invoice_id}",
        headers=headers,
    )
    assert retrieved.status_code == 200, retrieved.text
    assert retrieved.json()["id"] == invoice_id


def test_update_invoice_status(client):
    from app.models.invoice import Invoice

    headers = register_and_login(client, "invoice-status@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry = create_time_entry(client, headers, task_id)
    assert entry.status_code == 201, entry.text

    created = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert created.status_code == 201, created.text
    invoice_id = created.json()["id"]

    def update_status(new_status):
        return client.patch(
            f"/invoices/{invoice_id}/status",
            headers=headers,
            json={"status": new_status},
        )

    # Repeating the current status is allowed.
    response = update_status("draft")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "draft"

    # draft -> sent is allowed.
    response = update_status("sent")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "sent"

    # Repeating sent is allowed.
    response = update_status("sent")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "sent"

    # sent -> draft is allowed.
    response = update_status("draft")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "draft"

    # draft -> paid is rejected.
    response = update_status("paid")
    assert response.status_code == 409
    assert "draft" in response.json()["detail"]
    assert "paid" in response.json()["detail"]

    # The rejected transition must leave the status unchanged.
    response = client.get(f"/invoices/{invoice_id}", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "draft"

    # draft -> sent -> paid is allowed.
    response = update_status("sent")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "sent"

    response = update_status("paid")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "paid"

    with TestingSessionLocal() as db:
        paid_at = db.get(Invoice, invoice_id).paid_at
    assert paid_at is not None

    # Repeating paid is allowed, but paid cannot move backwards.
    response = update_status("paid")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "paid"

    with TestingSessionLocal() as db:
        assert db.get(Invoice, invoice_id).paid_at == paid_at

    for invalid_status in ("draft", "sent"):
        response = update_status(invalid_status)
        assert response.status_code == 409
        assert "paid" in response.json()["detail"]

    # Paid remains final after rejected transitions.
    response = client.get(f"/invoices/{invoice_id}", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "paid"


def test_delete_invoice_releases_time_entries(client):
    headers = register_and_login(client, "invoice-delete@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry = create_time_entry(client, headers, task_id)
    assert entry.status_code == 201, entry.text
    entry_id = entry.json()["id"]

    created = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry_id],
        },
    )
    assert created.status_code == 201, created.text
    invoice_id = created.json()["id"]

    deleted = client.delete(
        f"/invoices/{invoice_id}",
        headers=headers,
    )
    assert deleted.status_code == 204

    db = TestingSessionLocal()
    try:
        time_entry = db.get(TimeEntry, entry_id)
        assert time_entry is not None
        assert time_entry.invoice_id is None
        assert time_entry.billed is False
    finally:
        db.close()

    retrieved = client.get(
        f"/invoices/{invoice_id}",
        headers=headers,
    )
    assert retrieved.status_code == 404


def test_invoice_requires_authentication(client):
    response = client.get("/invoices")
    assert response.status_code == 401


def test_cannot_access_another_users_invoice(client):
    owner = register_and_login(client, "invoice-owner@example.com")
    visitor = register_and_login(client, "invoice-visitor@example.com")

    client_id, task_id = create_invoice_context(client, owner)
    entry = create_time_entry(client, owner, task_id)
    assert entry.status_code == 201, entry.text

    created = client.post(
        "/invoices",
        headers=owner,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert created.status_code == 201, created.text
    invoice = created.json()
    assert len(invoice["items"]) == 1
    invoice_id = invoice["id"]

    retrieved = client.get(
        f"/invoices/{invoice_id}",
        headers=visitor,
    )
    assert retrieved.status_code == 404

    deleted = client.delete(
        f"/invoices/{invoice_id}",
        headers=visitor,
    )
    assert deleted.status_code == 404

    listed = client.get("/invoices", headers=visitor)
    assert listed.status_code == 200
    assert all(item["id"] != invoice_id for item in listed.json())


def test_cannot_create_invoice_for_another_users_client(client):
    owner = register_and_login(client, "invoice-client-owner@example.com")
    visitor = register_and_login(client, "invoice-client-visitor@example.com")

    client_id, _ = create_invoice_context(client, owner)

    response = client.post(
        "/invoices",
        headers=visitor,
        json={
            "client_id": client_id,
            "time_entry_ids": [1],
        },
    )
    assert response.status_code == 404


def test_duplicate_time_entry_ids_are_rejected(client):
    headers = register_and_login(client, "invoice-duplicate@example.com")
    client_id, _ = create_invoice_context(client, headers)

    response = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [1, 1],
        },
    )
    assert response.status_code == 422


def test_already_invoiced_time_entry_cannot_be_invoiced_again(client):
    headers = register_and_login(client, "invoice-repeat@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry = create_time_entry(client, headers, task_id)
    assert entry.status_code == 201, entry.text
    entry_id = entry.json()["id"]

    payload = {
        "client_id": client_id,
        "time_entry_ids": [entry_id],
    }

    first = client.post("/invoices", headers=headers, json=payload)
    assert first.status_code == 201, first.text

    second = client.post("/invoices", headers=headers, json=payload)
    assert second.status_code == 409, second.text


def test_invalid_invoice_status_is_rejected(client):
    headers = register_and_login(client, "invoice-invalid-status@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry = create_time_entry(client, headers, task_id)
    assert entry.status_code == 201, entry.text

    created = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert created.status_code == 201, created.text

    response = client.patch(
        f"/invoices/{created.json()['id']}/status",
        headers=headers,
        json={"status": "cancelled"},
    )
    assert response.status_code == 422


def test_invoice_total_overflow_is_rejected_without_billing_entries(client):
    headers = register_and_login(client, "invoice-overflow@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    # Use the maximum supported hourly rate.
    updated_client = client.patch(
        f"/clients/{client_id}",
        headers=headers,
        json={"hourly_rate_cents": 2_147_483_647},
    )
    assert updated_client.status_code == 200, updated_client.text

    # 1440 minutes is valid, but its invoice amount exceeds the limit.
    entry = create_time_entry(
        client,
        headers,
        task_id,
        minutes=1440,
    )
    assert entry.status_code == 201, entry.text
    entry_id = entry.json()["id"]

    response = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry_id],
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Invoice total exceeds the maximum supported amount"
    )

    invoices = client.get("/invoices", headers=headers)
    assert invoices.status_code == 200, invoices.text
    assert invoices.json() == []

    db = TestingSessionLocal()
    try:
        saved_entry = db.query(TimeEntry).filter(TimeEntry.id == entry_id).first()
        assert saved_entry is not None
        assert saved_entry.billed is False
        assert saved_entry.invoice_id is None
    finally:
        db.close()


def test_invoice_total_rounds_to_nearest_cent(client):
    headers = register_and_login(client, "invoice-rounding@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry = create_time_entry(client, headers, task_id, 50)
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
    assert response.json()["total_cents"] == 4167


def test_cannot_invoice_time_entry_from_another_client(client):
    headers = register_and_login(client, "invoice-other-client@example.com")
    client_id, _ = create_invoice_context(client, headers)

    other_client_id = create_client(client, headers, "Second Client")
    other_project_id = create_project(
        client, headers, other_client_id, "Second Project"
    )
    other_task = create_task(client, headers, other_project_id, "Other task")
    assert other_task.status_code == 201, other_task.text

    entry = create_time_entry(client, headers, other_task.json()["id"])
    assert entry.status_code == 201, entry.text

    response = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert response.status_code == 404


def test_cannot_update_status_of_another_users_invoice(client):
    owner = register_and_login(client, "invoice-status-owner@example.com")
    visitor = register_and_login(client, "invoice-status-visitor@example.com")

    client_id, task_id = create_invoice_context(client, owner)
    entry = create_time_entry(client, owner, task_id)
    assert entry.status_code == 201, entry.text

    created = client.post(
        "/invoices",
        headers=owner,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert created.status_code == 201, created.text
    invoice_id = created.json()["id"]

    response = client.patch(
        f"/invoices/{invoice_id}/status",
        headers=visitor,
        json={"status": "paid"},
    )
    assert response.status_code == 404

    still_draft = client.get(f"/invoices/{invoice_id}", headers=owner)
    assert still_draft.json()["status"] == "draft"


def test_paid_invoice_cannot_be_deleted(client):
    headers = register_and_login(client, "invoice-paid-delete@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry = create_time_entry(client, headers, task_id)
    assert entry.status_code == 201, entry.text

    created = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert created.status_code == 201, created.text
    invoice_id = created.json()["id"]

    sent = client.patch(
        f"/invoices/{invoice_id}/status",
        headers=headers,
        json={"status": "sent"},
    )
    assert sent.status_code == 200, sent.text

    updated = client.patch(
        f"/invoices/{invoice_id}/status",
        headers=headers,
        json={"status": "paid"},
    )
    assert updated.status_code == 200, updated.text

    deleted = client.delete(
        f"/invoices/{invoice_id}",
        headers=headers,
    )
    assert deleted.status_code == 409

    retrieved = client.get(
        f"/invoices/{invoice_id}",
        headers=headers,
    )
    assert retrieved.status_code == 200
    assert retrieved.json()["status"] == "paid"


def test_invoice_details_include_number_dates_and_items(client):
    from datetime import datetime, timedelta, timezone

    headers = register_and_login(client, "invoice-details@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry_one = create_time_entry(client, headers, task_id, 60)
    entry_two = create_time_entry(client, headers, task_id, 30)

    created = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [
                entry_one.json()["id"],
                entry_two.json()["id"],
            ],
        },
    )

    assert created.status_code == 201, created.text
    invoice = created.json()

    today = datetime.now(timezone.utc).date()
    assert invoice["invoice_number"] == f"INV-{invoice['id']:04d}"
    assert invoice["issue_date"] == today.isoformat()
    assert invoice["due_date"] == (today + timedelta(days=14)).isoformat()

    assert invoice["total_cents"] == 7500
    assert len(invoice["items"]) == 2

    first_item, second_item = invoice["items"]

    assert first_item["description"] == ("Prepare invoice report - 2026-10-28")
    assert first_item["minutes"] == 60
    assert first_item["unit_rate_cents"] == 5000
    assert first_item["amount_cents"] == 5000

    assert second_item["description"] == ("Prepare invoice report - 2026-10-28")
    assert second_item["minutes"] == 30
    assert second_item["unit_rate_cents"] == 5000
    assert second_item["amount_cents"] == 2500

    assert invoice["total_cents"] == sum(
        item["amount_cents"] for item in invoice["items"]
    )

    retrieved = client.get(
        f"/invoices/{invoice['id']}",
        headers=headers,
    )
    assert retrieved.status_code == 200, retrieved.text
    assert len(retrieved.json()["items"]) == 2


def test_invoice_items_keep_original_hourly_rate_snapshot(client):
    headers = register_and_login(client, "invoice-rate-snapshot@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry = create_time_entry(client, headers, task_id, 60)
    assert entry.status_code == 201, entry.text

    created = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert created.status_code == 201, created.text

    invoice_id = created.json()["id"]
    original_item = created.json()["items"][0]

    assert original_item["unit_rate_cents"] == 5000
    assert original_item["amount_cents"] == 5000

    updated_client = client.patch(
        f"/clients/{client_id}",
        headers=headers,
        json={"hourly_rate_cents": 8000},
    )
    assert updated_client.status_code == 200, updated_client.text
    assert updated_client.json()["hourly_rate_cents"] == 8000

    retrieved = client.get(
        f"/invoices/{invoice_id}",
        headers=headers,
    )
    assert retrieved.status_code == 200, retrieved.text

    item = retrieved.json()["items"][0]
    assert item["unit_rate_cents"] == 5000
    assert item["amount_cents"] == 5000
    assert retrieved.json()["total_cents"] == 5000


def test_invoice_overdue_is_calculated_from_status_and_due_date(client):
    from datetime import datetime, timedelta, timezone

    from app.models.invoice import Invoice

    headers = register_and_login(client, "invoice-overdue@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry = create_time_entry(client, headers, task_id)
    assert entry.status_code == 201, entry.text

    created = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert created.status_code == 201, created.text

    invoice_id = created.json()["id"]
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    today = datetime.now(timezone.utc).date()

    db = TestingSessionLocal()
    try:
        invoice = db.get(Invoice, invoice_id)
        invoice.status = "sent"
        invoice.due_date = yesterday
        db.commit()
    finally:
        db.close()

    overdue = client.get(
        f"/invoices/{invoice_id}",
        headers=headers,
    )
    assert overdue.status_code == 200, overdue.text
    assert overdue.json()["is_overdue"] is True

    db = TestingSessionLocal()
    try:
        invoice = db.get(Invoice, invoice_id)
        invoice.due_date = today
        db.commit()
    finally:
        db.close()

    due_today = client.get(
        f"/invoices/{invoice_id}",
        headers=headers,
    )
    assert due_today.status_code == 200, due_today.text
    assert due_today.json()["is_overdue"] is False

    db = TestingSessionLocal()
    try:
        invoice = db.get(Invoice, invoice_id)
        invoice.due_date = yesterday
        invoice.status = "draft"
        db.commit()
    finally:
        db.close()

    draft = client.get(
        f"/invoices/{invoice_id}",
        headers=headers,
    )
    assert draft.status_code == 200, draft.text
    assert draft.json()["is_overdue"] is False


def test_delete_invoice_removes_items_and_releases_time_entries(client):
    from app.models.invoice_item import InvoiceItem

    headers = register_and_login(client, "invoice-delete-items@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry = create_time_entry(client, headers, task_id)
    assert entry.status_code == 201, entry.text
    entry_id = entry.json()["id"]

    created = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry_id],
        },
    )
    assert created.status_code == 201, created.text

    invoice_id = created.json()["id"]

    db = TestingSessionLocal()
    try:
        assert (
            db.query(InvoiceItem).filter(InvoiceItem.invoice_id == invoice_id).count()
            == 1
        )
    finally:
        db.close()

    deleted = client.delete(
        f"/invoices/{invoice_id}",
        headers=headers,
    )
    assert deleted.status_code == 204, deleted.text

    db = TestingSessionLocal()
    try:
        assert (
            db.query(InvoiceItem).filter(InvoiceItem.invoice_id == invoice_id).count()
            == 0
        )

        released_entry = db.get(TimeEntry, entry_id)
        assert released_entry is not None
        assert released_entry.billed is False
        assert released_entry.invoice_id is None
    finally:
        db.close()


def test_download_invoice_pdf(client):
    headers = register_and_login(client, "invoice-pdf@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry = create_time_entry(client, headers, task_id, 60)
    assert entry.status_code == 201, entry.text

    created = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert created.status_code == 201, created.text

    invoice_id = created.json()["id"]
    response = client.get(
        f"/invoices/{invoice_id}/pdf",
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.content.startswith(b"%PDF")
    assert response.headers["content-type"] == "application/pdf"
    assert f"INV-{invoice_id:04d}.pdf" in response.headers["content-disposition"]


def test_download_invoice_pdf_requires_authentication(client):
    response = client.get("/invoices/1/pdf")
    assert response.status_code == 401


def test_download_invoice_pdf_hides_another_users_invoice(client):
    owner_headers = register_and_login(client, "invoice-pdf-owner@example.com")
    client_id, task_id = create_invoice_context(client, owner_headers)

    entry = create_time_entry(client, owner_headers, task_id)
    assert entry.status_code == 201, entry.text

    created = client.post(
        "/invoices",
        headers=owner_headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert created.status_code == 201, created.text

    other_headers = register_and_login(client, "invoice-pdf-other@example.com")
    response = client.get(
        f"/invoices/{created.json()['id']}/pdf",
        headers=other_headers,
    )

    assert response.status_code == 404


def read_pdf_text(content):
    reader = PdfReader(BytesIO(content))
    return "\n".join(page.extract_text() for page in reader.pages)


def test_invoice_pdf_shows_items_and_total(client):
    headers = register_and_login(client, "invoice-pdf-text@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry_one = create_time_entry(client, headers, task_id, 60)
    entry_two = create_time_entry(client, headers, task_id, 30)
    created = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [
                entry_one.json()["id"],
                entry_two.json()["id"],
            ],
        },
    )
    assert created.status_code == 201, created.text
    invoice = created.json()

    response = client.get(f"/invoices/{invoice['id']}/pdf", headers=headers)
    assert response.status_code == 200, response.text

    text = read_pdf_text(response.content)
    assert invoice["invoice_number"] in text
    assert "Invoice Test Client" in text
    assert "INR 50.00" in text
    assert "INR 25.00" in text
    assert "Total: INR 75.00" in text


def test_invoice_pdf_for_invoice_without_items(client):
    from app.models.invoice_item import InvoiceItem

    headers = register_and_login(client, "invoice-pdf-legacy@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    entry = create_time_entry(client, headers, task_id, 60)
    created = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"]],
        },
    )
    assert created.status_code == 201, created.text
    invoice_id = created.json()["id"]

    db = TestingSessionLocal()
    try:
        db.query(InvoiceItem).filter(InvoiceItem.invoice_id == invoice_id).delete()
        db.commit()
    finally:
        db.close()

    response = client.get(f"/invoices/{invoice_id}/pdf", headers=headers)
    assert response.status_code == 200, response.text

    text = read_pdf_text(response.content)
    assert "Billed time" in text
    assert "Total: INR 50.00" in text


def test_invoice_total_with_multiple_line_items_and_rate(client):
    headers = register_and_login(client, "invoice-multiple-items-rate@example.com")
    client_id, task_id = create_invoice_context(client, headers)

    updated = client.patch(
        f"/clients/{client_id}",
        headers=headers,
        json={"hourly_rate_cents": 7200},
    )
    assert updated.status_code == 200, updated.text

    entries = [
        create_time_entry(client, headers, task_id, 30),
        create_time_entry(client, headers, task_id, 45),
        create_time_entry(client, headers, task_id, 60),
    ]
    assert all(entry.status_code == 201 for entry in entries)

    response = client.post(
        "/invoices",
        headers=headers,
        json={
            "client_id": client_id,
            "time_entry_ids": [entry.json()["id"] for entry in entries],
        },
    )

    assert response.status_code == 201, response.text
    invoice = response.json()

    assert len(invoice["items"]) == 3
    assert [item["unit_rate_cents"] for item in invoice["items"]] == [
        7200, 7200, 7200
    ]
    assert [item["amount_cents"] for item in invoice["items"]] == [
        3600, 5400, 7200
    ]
    assert invoice["total_cents"] == 16200


def test_invoice_rejects_missing_time_entry_ids(client):
    headers = register_and_login(client, "invoice-missing-entries@example.com")
    client_id, _ = create_invoice_context(client, headers)

    response = client.post(
        "/invoices",
        headers=headers,
        json={"client_id": client_id},
    )
    assert response.status_code == 422


def test_invoice_rejects_invalid_client_id_type(client):
    headers = register_and_login(client, "invoice-invalid-client-type@example.com")

    response = client.post(
        "/invoices",
        headers=headers,
        json={"client_id": "not-an-id", "time_entry_ids": [1]},
    )
    assert response.status_code == 422
