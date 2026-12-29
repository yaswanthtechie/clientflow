
from datetime import UTC, datetime, timedelta

from app.config import settings
from app.database import SessionLocal
from app.models import Client, Invoice, InvoiceItem, Project, Task, TimeEntry, User
from app.security import hash_password

DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "ClientFlowDemo123!"


def seed_demo_data() -> None:
    if settings.app_env.lower() in {"production", "prod"}:
        raise SystemExit("Demo seeding is disabled in production.")

    db = SessionLocal()

    try:
        existing_user = db.query(User).filter(User.email == DEMO_EMAIL).first()

        if existing_user:
            print(f"Demo data already exists for {DEMO_EMAIL}. Nothing to do.")
            return

        user = User(
            email=DEMO_EMAIL,
            password_hash=hash_password(DEMO_PASSWORD),
        )
        db.add(user)
        db.flush()

        clients = [
            Client(
                user_id=user.id,
                name="Acme Technologies",
                email="billing@acme.example",
                hourly_rate_cents=500000,
            ),
            Client(
                user_id=user.id,
                name="Bright Solutions",
                email="accounts@bright.example",
                hourly_rate_cents=400000,
            ),
            Client(
                user_id=user.id,
                name="GreenLeaf Studios",
                email="finance@greenleaf.example",
                hourly_rate_cents=350000,
            ),
        ]
        db.add_all(clients)
        db.flush()

        project_specs = [
            (0, "Website Redesign"),
            (0, "Customer Portal"),
            (1, "Mobile App"),
            (1, "API Integration"),
            (2, "Branding Website"),
        ]

        projects = []
        for client_index, project_name in project_specs:
            project = Project(
                client_id=clients[client_index].id,
                name=project_name,
                status="active",
            )
            projects.append(project)

        db.add_all(projects)
        db.flush()

        tasks = []
        for project in projects:
            tasks.extend(
                [
                    Task(project_id=project.id, title="Planning and research"),
                    Task(
                        project_id=project.id,
                        title="Development and testing",
                    ),
                ]
            )

        db.add_all(tasks)
        db.flush()

        today = datetime.now(UTC).date()
        entry_specs = [
            (0, 90, 5),
            (1, 120, 18),
            (2, 150, 8),
            (3, 60, 48),
            (4, 120, 62),
            (5, 90, 12),
            (6, 180, 27),
            (7, 60, 42),
            (8, 120, 68),
            (9, 90, 82),
        ]

        entries = [
            TimeEntry(
                task_id=tasks[task_index].id,
                minutes=minutes,
                worked_on=today - timedelta(days=days_ago),
                billed=False,
            )
            for task_index, minutes, days_ago in entry_specs
        ]

        db.add_all(entries)
        db.flush()

        now = datetime.now(UTC)

        # Every invoice is issued on or after the day its work was done,
        # and is due 14 days after it is issued.
        invoice_specs = [
            {
                "entry_index": 0,
                "status": "paid",
                "issue_date": today - timedelta(days=4),
                "due_date": today + timedelta(days=10),
                "paid_at": now,
            },
            {
                "entry_index": 1,
                "status": "sent",
                "issue_date": today - timedelta(days=17),
                "due_date": today - timedelta(days=3),
                "paid_at": None,
            },
            {
                "entry_index": 2,
                "status": "sent",
                "issue_date": today - timedelta(days=7),
                "due_date": today + timedelta(days=7),
                "paid_at": None,
            },
            {
                "entry_index": 3,
                "status": "draft",
                "issue_date": today,
                "due_date": today + timedelta(days=14),
                "paid_at": None,
            },
            {
                "entry_index": 4,
                "status": "paid",
                "issue_date": today - timedelta(days=60),
                "due_date": today - timedelta(days=46),
                "paid_at": now - timedelta(days=50),
            },
        ]

        for spec in invoice_specs:
            entry = entries[spec["entry_index"]]
            task = tasks[spec["entry_index"]]
            project = projects[spec["entry_index"] // 2]

            client = next(
                client for client in clients if client.id == project.client_id
            )

            amount_cents = (
                entry.minutes * client.hourly_rate_cents + 30
            ) // 60

            invoice = Invoice(
                client_id=client.id,
                total_cents=amount_cents,
                status=spec["status"],
                issue_date=spec["issue_date"],
                due_date=spec["due_date"],
                paid_at=spec["paid_at"],
            )
            db.add(invoice)
            db.flush()

            entry.invoice_id = invoice.id
            entry.billed = True

            db.add(
                InvoiceItem(
                    invoice_id=invoice.id,
                    time_entry_id=entry.id,
                    description=f"{task.title} - {entry.worked_on.isoformat()}",
                    minutes=entry.minutes,
                    unit_rate_cents=client.hourly_rate_cents,
                    amount_cents=amount_cents,
                )
            )

        db.commit()

        print("ClientFlow demo data created successfully.")
        print(f"Email: {DEMO_EMAIL}")
        print(f"Password: {DEMO_PASSWORD}")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo_data()
