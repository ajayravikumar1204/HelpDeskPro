# HelpDesk Pro — Customer Support & Ticket Management

A role-based customer support ticketing application built with **Django** and **Django REST Framework**.

## Features
- **Authentication & Role-Based Access Control (RBAC)**
  - **Superuser:** Full ticket access, including customer name/email visibility, search, editing, and agent assignment.
  - **Staff:** Can view, filter, comment on, and update tickets while customer details (`customer_name`, `email`) are hidden and protected from modification on the backend.
  - **Customer:** Can create tickets, view only their own tickets, and post replies. Attempting to view another customer's ticket returns `404`.
- **Ticketing, Categories & Workflows**
  - Auto-generated unique `ticket_number` (e.g., `HD-0001`).
  - Ticket categories (`Category` model) and staff agent assignment (`assigned_to`).
  - Full status workflow: `Open` → `In Progress` → `Waiting for Customer` → `Resolved` → `Closed`.
- **SLA Rules & Overdue Tracking**
  - Automatically sets `due_at` based on priority (`Critical` = 4h, `High` = 8h, `Medium` = 24h, `Low` = 48h) using timezone-aware timestamps.
  - Stamps `resolved_at` when a ticket is resolved or closed and clears it if reopened.
  - Exposes a live `is_overdue` property and an **Overdue** count on the dashboard.
- **Audit History (`TicketHistory`)**
  - Logs changes to `subject`, `priority`, `status`, and `assigned_to` with `changed_by`, `old_value`, `new_value`, and `changed_at`.
- **Comments & Filtering**
  - Per-ticket comment threads, keyword search, and filtering by status, priority, category, and assignee.
- **REST API**
  - DRF `TicketViewSet`, `CategoryViewSet`, role-aware serialization (`TicketSerializer` / `TicketRestrictedSerializer`), and `django-filter` support.
- **Automated Tests**
  - 16 passing tests covering SLA math, `resolved_at`, `is_overdue`, unique `ticket_number`, unauthenticated access, customer isolation, staff privacy/restrictions, assignment permissions, comment authorship, validation, filtering, search, and `TicketHistory` logging.

## Tech Stack
- Python 3.15
- Django 6.1.3
- Django REST Framework 3.18.3
- `django-filter` 26.2
- SQLite (local development)
- HTML / CSS (Django Templates)

## API Endpoints
- `GET / POST /api/tickets/` — List permitted tickets / Create ticket
- `GET / PATCH / DELETE /api/tickets/{id}/` — Retrieve / Update / Delete permitted ticket
- `POST /api/tickets/{id}/assign/` — Assign ticket to a staff agent (superuser only)
- `GET / POST /api/tickets/{id}/comments/` — View or add comments
- `GET /api/tickets/{id}/history/` — View ticket audit history
- `GET /api/categories/` — List ticket categories
- `GET /api/dashboard/summary/` — Role-aware dashboard metrics and agent workload

## Local Setup
```powershell
git clone https://github.com/ajayravikumar1204/HelpDeskPro.git
cd HelpDeskPro
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver