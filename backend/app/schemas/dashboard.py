from pydantic import BaseModel


class InvoiceTotals(BaseModel):
    unpaid_cents: int
    paid_cents: int
    overdue_count: int
    overdue_cents: int
    income_this_month_cents: int


class DashboardResponse(BaseModel):
    total_clients: int
    active_projects: int
    total_hours_logged_this_month: float
    invoice_totals: InvoiceTotals
