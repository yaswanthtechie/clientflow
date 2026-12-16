# Application Flow

| Screen | User action | API action | Result |
| --- | --- | --- | --- |
| Registration | Create an account | `POST /auth/register` | Create account and allow login |
| Login | Submit credentials | `POST /auth/login` | Receive JWT access token and open dashboard |
| Dashboard | Open dashboard | `GET /dashboard` | Show client, project, hours, invoice totals, overdue invoices and income this month |
| Clients | Add or update a client | `POST /clients`, `PATCH /clients/{client_id}` | Save client details and hourly rate |
| Clients | Delete a client | `DELETE /clients/{client_id}` | Remove the client |
| Projects | Create or update a project | `POST /projects`, `PATCH /projects/{project_id}` | Save project and show total, billed, and unbilled hours |
| Projects | Archive, reopen or delete a project | `PATCH /projects/{project_id}`, `DELETE /projects/{project_id}` | Change the project status or remove the project |
| Tasks | Create a task | `POST /tasks` | Add a task to a project |
| Tasks | Update or delete a task | `PATCH /tasks/{task_id}`, `DELETE /tasks/{task_id}` | Change the task or remove it |
| Time Entries | Record work time | `POST /time-entries` | Save time entry (1 to 1,440 minutes) and update project totals |
| Time Entries | Delete a time entry | `DELETE /time-entries/{entry_id}` | Remove the entry; billed entries return 409 |
| Invoice builder | Select unbilled time entries | `POST /invoices` | Create a draft invoice with invoice items |
| Invoices | View invoice history | `GET /invoices` | List invoices with number, dates, status and overdue label |
| Invoice details | View invoice | `GET /invoices/{invoice_id}` | Show invoice details and totals |
| Invoice details | Change invoice status | `PATCH /invoices/{invoice_id}/status` | Draft to sent, sent to paid or back to draft; other changes return 409 |
| Invoice details | Delete an invoice | `DELETE /invoices/{invoice_id}` | Remove an unpaid invoice and its items and release its time entries; paid invoices return 409 |
| Invoice export | Download invoice PDF | `GET /invoices/{invoice_id}/pdf` | Download invoice PDF |
| Time Entries | Export time entries | `GET /export/time-entries.csv` | Download time-entry CSV |

| Reports | View project hours | `GET /reports/project-hours` | Show project hours grouped by project and client, including total, billed and unbilled minutes; optional inclusive `from` and `to` date filters |
| Reports | View monthly income | `GET /reports/income-by-month` | Show invoiced and paid amounts for the last 12 months; invoiced amounts use invoice issue dates and paid amounts use recorded payment dates |
