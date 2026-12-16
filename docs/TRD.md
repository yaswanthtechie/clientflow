# Technical Requirements Document

## Architecture

ClientFlow uses a React JavaScript frontend that communicates with a FastAPI REST API through Axios. The backend validates requests, enforces JWT-based user ownership, applies business rules, and persists data in PostgreSQL using SQLAlchemy.

## Technology Stack

- Frontend: React, JavaScript, Vite, Axios, React Router
- Backend: FastAPI, Pydantic, SQLAlchemy
- Database: PostgreSQL
- Migrations: Alembic
- Containerization: Docker Compose
- Testing: Pytest

## Core Technical Requirements

- Protected resources must belong to the authenticated user.
- JWT authentication is required for protected API endpoints.
- React uses a shared Axios API client for API requests and token attachment.
- Backend calculates invoice totals; frontend values are not the source of truth.
- Invoice items preserve billing details used when the invoice is created.
- Invoice status moves are draft to sent, and sent to paid or back to draft. Paid invoices are final. Any other change returns 409.
- The dashboard counts an invoice as overdue when it is sent and its due date is before today in UTC.
- Income this month is the total of paid invoices whose payment time (`paid_at`) is in the current UTC month.
- `paid_at` is set when an invoice moves from sent to paid. Invoices paid before this column existed have no payment time, so they are not counted in income this month.
- Money is stored as integer paise. Dates use UTC.
- Each invoice line is rounded as (minutes times rate + 30) // 60, and the invoice total is the sum of its lines. A total above 2,147,483,647 paise returns 422.
- The due date is 14 days after the issue date. Overdue is calculated (sent and past the due date, in UTC) and is not stored.
- Invoice PDFs write amounts as INR, because the standard PDF fonts have no rupee sign. They also cannot show non-Latin characters in names.
- Time entries cannot exceed 1,440 minutes (24 hours).
- Project totals include total, billed, and unbilled minutes.
- Project totals are retrieved efficiently without a separate query for every project.
- CSV exports must escape formula-like cell values.
- Invoice PDFs and time-entry CSV files are downloadable through authenticated endpoints.
- CORS permits the configured frontend origin.
- Database schema changes use Alembic migrations.

- Reports include every project owned by the authenticated user, including projects with no time entries.
- Project-hours reports include project name, client name, total minutes, billed minutes, and unbilled minutes.
- Project-hours reports support optional `from` and `to` date filters on `TimeEntry.worked_on`. Both boundaries are inclusive, and `from` must not be after `to`.
- Monthly income reports include the current month and previous 11 months, including months with no invoice activity.
- Invoiced amounts include sent and paid invoices grouped by invoice issue date.
- Paid amounts include paid invoices grouped by `paid_at`. Legacy paid invoices without `paid_at` are excluded from paid amounts.
- Report queries must aggregate data in the database and enforce authenticated-user ownership.
- The invoice list supports an optional `overdue=true` filter. It returns only sent invoices whose due date is before the current UTC date.

## API Contract

### Authentication
- `POST /auth/register`
- `POST /auth/login`
- `GET /auth/me`

### Clients
- `POST /clients`
- `GET /clients`
- `GET /clients/{client_id}`
- `PATCH /clients/{client_id}`
- `DELETE /clients/{client_id}`

### Projects and Tasks
- `POST /projects`
- `GET /projects`
- `GET /projects/{project_id}`
- `PATCH /projects/{project_id}`
- `DELETE /projects/{project_id}`
- `POST /tasks`
- `GET /tasks`
- `GET /tasks/{task_id}`
- `PATCH /tasks/{task_id}`
- `DELETE /tasks/{task_id}`

### Time Entries
- `POST /time-entries`
- `GET /time-entries`
- `DELETE /time-entries/{entry_id}`
- `GET /export/time-entries.csv`

### Invoices
- `POST /invoices`
- `GET /invoices`
- `GET /invoices/{invoice_id}`
- `PATCH /invoices/{invoice_id}/status`
- `DELETE /invoices/{invoice_id}`
- `GET /invoices/{invoice_id}/pdf`

### Dashboard and Health
- `GET /dashboard`
- `GET /health`
- `GET /health/ready`


### Reports
- `GET /reports/project-hours`
- `GET /reports/income-by-month`
## Docker Setup

Docker Compose runs the PostgreSQL database, FastAPI backend, and React frontend. The backend applies Alembic migrations during container startup. If a time entry is longer than 1,440 minutes, the time entry migration stops with a message and the backend does not start until that entry is fixed or deleted.
