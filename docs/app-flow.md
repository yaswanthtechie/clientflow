# Application Flow

| Screen | User action | API action | Result |
| --- | --- | --- | --- |
| Registration | Create an account | `POST /auth/register` | Create account and allow login |
| Login | Submit credentials | `POST /auth/login` | Receive JWT access token and open dashboard |
| Dashboard | Open dashboard | `GET /dashboard` | Show client, project, hours, and invoice metrics |
| Clients | Add or update a client | `POST /clients`, `PATCH /clients/{client_id}` | Save client details and hourly rate |
| Projects | Create or update a project | `POST /projects`, `PATCH /projects/{project_id}` | Save project and show total, billed, and unbilled hours |
| Tasks | Create a task | `POST /tasks` | Add a task to a project |
| Time Entries | Record work time | `POST /time-entries` | Save time entry and update project totals |
| Invoice builder | Select unbilled time entries | `POST /invoices` | Create a draft invoice with invoice items |
| Invoice details | View invoice | `GET /invoices/{invoice_id}` | Show invoice details and totals |
| Invoice details | Change invoice status | `PATCH /invoices/{invoice_id}/status` | Apply valid status transitions |
| Invoice export | Download invoice PDF | `GET /invoices/{invoice_id}/pdf` | Download invoice PDF |
| Time Entries | Export time entries | `GET /export/time-entries.csv` | Download time-entry CSV |
