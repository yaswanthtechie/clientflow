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
- Paid invoices are final and cannot transition to another status.
- Time entries cannot exceed 1,440 minutes (24 hours).
- Project totals include total, billed, and unbilled minutes.
- Project totals are retrieved efficiently without a separate query for every project.
- CSV exports must escape formula-like cell values.
- Invoice PDFs and time-entry CSV files are downloadable through authenticated endpoints.
- CORS permits the configured frontend origin.
- Database schema changes use Alembic migrations.

## API Contract

### Authentication
- `POST /auth/register`
- `POST /auth/login`
- `GET /auth/me`

### Clients
- `POST /clients`
- `GET /clients`
- `PATCH /clients/{client_id}`
- `DELETE /clients/{client_id}`

### Projects and Tasks
- `POST /projects`
- `GET /projects`
- `PATCH /projects/{project_id}`
- `POST /tasks`
- `GET /tasks`

### Time Entries
- `POST /time-entries`
- `GET /time-entries`
- `GET /export/time-entries.csv`

### Invoices
- `POST /invoices`
- `GET /invoices`
- `GET /invoices/{invoice_id}`
- `PATCH /invoices/{invoice_id}/status`
- `GET /invoices/{invoice_id}/pdf`

### Dashboard and Health
- `GET /dashboard`
- `GET /health`
- `GET /health/ready`

## Docker Setup

Docker Compose runs the PostgreSQL database, FastAPI backend, and React frontend. The backend applies Alembic migrations during container startup.
