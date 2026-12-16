
from pydantic import BaseModel


class ProjectHoursResponse(BaseModel):
    project_id: int
    project_name: str
    client_name: str
    total_minutes: int
    billed_minutes: int
    unbilled_minutes: int


class MonthlyIncomeResponse(BaseModel):
    month: str
    invoiced_cents: int
    paid_cents: int
