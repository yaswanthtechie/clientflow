
import pytest

from conftest import TestingSessionLocal

from app import seed
from app.models import Client, Invoice, User


@pytest.fixture(autouse=True)
def use_test_database(monkeypatch):
    monkeypatch.setattr(seed, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(seed.settings, "app_env", "development")


def count(model):
    with TestingSessionLocal() as db:
        return db.query(model).count()


def test_seed_creates_a_demo_user_who_can_log_in(client):
    seed.seed_demo_data()

    login = client.post(
        "/auth/login",
        json={"email": seed.DEMO_EMAIL, "password": seed.DEMO_PASSWORD},
    )
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = client.get("/dashboard", headers=headers)
    assert response.status_code == 200, response.text
    data = response.json()

    assert data["total_clients"] == 3
    assert data["active_projects"] == 5
    assert data["invoice_totals"]["overdue_count"] == 1
    assert data["invoice_totals"]["overdue_cents"] == 1000000
    assert data["invoice_totals"]["income_this_month_cents"] == 750000


def test_seed_twice_does_not_create_duplicates():
    seed.seed_demo_data()
    first = (count(User), count(Client), count(Invoice))

    seed.seed_demo_data()

    assert (count(User), count(Client), count(Invoice)) == first


def test_seed_refuses_to_run_in_production(monkeypatch):
    monkeypatch.setattr(seed.settings, "app_env", "production")

    with pytest.raises(SystemExit):
        seed.seed_demo_data()

    assert count(User) == 0
