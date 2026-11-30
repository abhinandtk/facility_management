# PropKeep — Property Maintenance & Complaint Management System

A production-quality, single-deployment Django application for managing residential property maintenance complaints, supervisor reviews, technician dispatch, SLA tracking, notifications, and analytics.

## Features

- **Three Role-Based Portals**:
  - **Tenant Portal**: Register complaints with photo attachments, track real-time status & timeline, add additional information, confirm resolution, rate service (1–5 stars), and request reopening.
  - **Supervisor / Facility Manager Portal**: Facility dashboard with Chart.js analytics, Complaint Inbox, review/prioritization, technician assignment & scheduling, work verification/return, SLA monitoring & configuration, property/building/apartment/user administration, and CSV exports.
  - **Maintenance Technician Portal**: Mobile-friendly field interface with large action buttons, accept/decline assignments, arrival check-in, start work, progress updates, before/after photo evidence, material usage tracking, and completion reporting.
- **Controlled Status Workflows**: Separate, validated state machines for `Complaint` (12 statuses) and `WorkOrder` (13 statuses) with immutable history and audit logging.
- **SLA Management**: Configurable response, assignment, arrival, and resolution targets per priority (`Emergency`, `High`, `Medium`, `Low`), pause/resume tracking, breach escalation, and automated monitoring command.

## Tech Stack


- **Backend**: Python, Django 6.x
- **Frontend**: Django Templates, Bootstrap 5.3, Custom CSS (`static/css/app.css`), Vanilla JS (`static/js/app.js`), Bootstrap Icons, Chart.js
- **Database**: PostgreSQL (with SQLite fallback for local development)

## Quick Start

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure environment variables**:
   Copy `.env.example` to `.env` and update PostgreSQL credentials (or set `DB_ENGINE=sqlite` for local SQLite):
   ```bash
   cp .env.example .env
   ```

3. **Run migrations & seed demo data**:
   ```bash
   python manage.py migrate
   python manage.py seed_data
   ```

4. **Run the development server**:
   ```bash
   python manage.py runserver
   ```

5. **Demo Credentials** (Password: `demo1234`):
   - **Tenant**: `tenant1` (Unit A-101)
   - **Supervisor**: `supervisor1`
   - **Technician**: `tech1`
   - **Admin**: `admin`

## Periodic SLA & Auto-Closure Task

Run via cron, Windows Task Scheduler, or Celery beat:
```bash
python manage.py check_sla
```

## Running Tests

```bash
python manage.py test
```
