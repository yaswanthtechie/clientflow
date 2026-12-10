# Week 3 Backlog

## Tracker

| Day | Issue | Work | PR | Status |
| --- | --- | --- | --- | --- |
| Monday | #54 | Invoice status rules and total limit | #59 | Done |
| Tuesday | #55 | Invoice number, dates, line items, overdue flag | #60 | Done |
| Wednesday | #56 | Invoice PDF and time entry CSV | #61 | Done |
| Thursday | #57 | Project hour totals and time entry limit | #62 | Done |
| Friday | #58 | Demo, code review, scorecard | #63 | In review |

## Completed

- [x] Add project time totals to the Projects API.
- [x] Display total, billed, and unbilled hours on the Projects page.
- [x] Enforce the 1,440-minute maximum for time entries.
- [x] Add a migration safety check for existing time entries above the limit.
- [x] Test project totals and time-entry validation.
- [ ] Start the application from a fresh clone using Docker Compose (not run: no Docker on this machine).
- [x] Verify registration, login, and dashboard access.
- [x] Create a client, project, task, and time entry.
- [x] Create an invoice and download its PDF.
- [x] Verify Draft to Sent to Paid invoice status transitions.
- [x] Verify an invalid Paid to Draft transition returns HTTP 409.
- [x] Verify invoiced time entries cannot be billed again.
- [x] Verify the dashboard reflects paid invoice totals.
- [x] Verify the time-entry CSV export.
- [x] Verify another user cannot access the invoice or its PDF.

## Documentation

- [x] Update the application flow in `docs/app-flow.md`.
- [x] Update technical requirements in `docs/TRD.md`.
- [ ] Add final Week 3 review evidence and screenshots.
- [ ] Record merged PR links and GitHub Actions results.

## Week 4 Preparation

- [ ] Review feedback from Week 3.
- [ ] Prioritize remaining bugs and improvements.
- [ ] Plan the next set of development tasks.
