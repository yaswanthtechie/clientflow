# ClientFlow

ClientFlow is a full-stack freelancer project and invoice management application. The application helps a freelancer manage clients, projects, tasks, billable time, invoices, and dashboard reporting.

## Stack

- Frontend: React, JavaScript, Vite, React Router, Axios
- Backend: Python, FastAPI, SQLAlchemy, Pydantic
- Database: PostgreSQL
- Runtime: Docker Compose

## Local development

### Start with Docker Compose

A root .env file is optional for local development. Docker Compose uses local-development defaults when environment variables are not provided.

These defaults include a public development JWT_SECRET_KEY, so always set your own JWT_SECRET_KEY in a .env file before running the application anywhere other than your own computer.

1. Start the application:

   ```powershell
   docker compose up --build -d
   ```

2. Create demo data:

   ```powershell
   docker compose exec backend python -m app.seed
   ```

3. Open:
   - Frontend: http://localhost:5173
   - API documentation: http://localhost:8000/docs
   - API health: http://localhost:8000/health
   - Database readiness: http://localhost:8000/health/ready

### Demo login

- Email: demo@example.com
- Password: ClientFlowDemo123!

The seed command creates 3 clients, 5 projects, tasks, time entries, and sample invoices (draft, sent, overdue, and paid).

Seeding is idempotent and disabled when APP_ENV=production.

### Reset the local database

To reset the database and recreate demo data:

```powershell
docker compose down -v
docker compose up --build -d
docker compose exec backend python -m app.seed
```

Warning: docker compose down -v permanently deletes the PostgreSQL volume and its data.

## Currency

ClientFlow uses Indian Rupees (INR) as its standard currency.
Monetary amounts are stored as integer minor units to avoid floating-point precision issues. INR's minor unit is the paise (100 paise = 1 INR); API and code field names use `cents` for this value (for example, `hourly_rate_cents`), and that term should be used consistently in code.

## Project documentation

- [Product requirements](docs/PRD.md)
- [Technical requirements](docs/TRD.md)
- [Application flow](docs/app-flow.md)
- [User flow](docs/user-flow.md)
- [Week 1 backlog](docs/week-1-backlog.md)

## Working agreement

- Create one branch per issue using `feature/<issue-name>`.
- Open a pull request for every issue.
- Keep `main` runnable and do not merge without passing checks.
- Friday is review day: demo completed work, explain decisions, and review tests and documentation.

## Database migrations

The backend uses SQLAlchemy and Alembic to manage database schema migrations.

1. Configure `DATABASE_URL` in `backend/.env` using the `postgresql+psycopg://` format. Never commit `.env` or expose database credentials.

2. Open a terminal in `backend` and apply pending migrations:

   ```powershell
   .\.venv\Scripts\python.exe -m alembic upgrade head
   ```

3. Check the current migration revision:

   ```powershell
   .\.venv\Scripts\python.exe -m alembic current
   ```

4. Create a migration after changing SQLAlchemy models:

   ```powershell
   .\.venv\Scripts\python.exe -m alembic revision -m "message"
   ```

   Review the generated migration before applying it with `alembic upgrade head`.

### Database readiness

- `GET /health` checks whether the API is running.
- `GET /health/ready` checks database connectivity using `SELECT 1`.
- Readiness returns HTTP `200` with `{"status":"ready"}` when the database is available, or HTTP `503` when it is unavailable.

### Backend environment setup

1. Copy `backend/.env.example` to `backend/.env`.
2. Replace the placeholder `DATABASE_URL` with your PostgreSQL connection URL.
3. Keep `backend/.env` private; never commit real credentials.

From the `backend` directory, run migrations:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
```

The `/health/ready` endpoint returns `200 OK` when the database is reachable and `503 Service Unavailable` when it is unavailable.

## Backend Test Coverage

Run backend tests with coverage from the project root:

```powershell
Push-Location .\backend
.\.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing -q
Pop-Location
```

