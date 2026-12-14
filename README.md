# DAMS: Digital Attachment Management System

A role-based Django web application for managing university students' industrial
attachment: applications, placements, supervisor allocation, documents, weekly
logbooks, feedback, assessment, notifications and reports.

> COMP 493 Systems Project. All demo data is **synthetic**: there are no real student records.

## Build status

| Increment | Scope | Status |
|---|---|---|
| 1 | Project setup, accounts and roles, security, organisations, user management, CSV import, audit log, UI theme | ✅ Done |
| 2 | Applications, documents, placements, supervisor allocation, notifications | ✅ Done |
| 3 | Logbooks, feedback, assessments, reports, system settings, final seed data | ✅ Done |

## Technology

Python 3.12 · Django 5.2 LTS · MySQL (SQLite fallback) · Django templates · Bootstrap 5 ·
Lucide and Bootstrap Icons · Inter font · anime.js (small animations) · vanilla JavaScript.
Front-end libraries are stored in `static/vendor/`, so the system works **without internet**.

## Project structure

```
attachment_system/
├── config/          settings.py (reads .env), urls.py
├── core/            shared code: AuditLog, role decorators/mixins, middleware,
│                    dashboards, seed_demo command, template tags
├── accounts/        custom User + profiles, login, password change,
│                    user management, CSV import (services.py holds the rules)
├── organisations/   host organisations (coordinator)
├── applications/    Application model + workflow (draft → submitted → approved/returned/rejected)
├── placements/      Placement, SupervisorAllocation (with history), coordinator's student list
├── documents/       Document uploads, protected downloads, coordinator verification
├── notifications/   Notification model, notify() (in-app + email), navbar unread count
├── logbooks/        Weekly LogbookEntry + Feedback, review queue, overdue-week rules
├── assessments/     Criteria (admin), one Assessment per assessor, computed totals, locking
├── reports/         Five filtered reports with CSV export (no models)
├── landing/         Public landing page at "/" (no models): view + content.py (all page text)
├── tools/           build_icon_sprite.py: rebuilds static/img/icons.svg (Lucide icons)
├── templates/       base.html, partials/, 403/404/500 pages, one folder per app
├── static/          css/style.css, js/main.js, vendor/ (Bootstrap, icons, anime.js)
└── media/           uploaded files (never served directly, never committed)
```

## Setup on Windows with VS Code

> A more detailed, beginner-friendly version with troubleshooting is in [`docs/SETUP_WINDOWS.md`](docs/SETUP_WINDOWS.md).

### 1. Install the tools
- **Python 3.12** from python.org. Tick *"Add python.exe to PATH"* during installation.
- **Git** from git-scm.com.
- **MySQL Server 8** and **MySQL Workbench** using the MySQL Installer for Windows
  (you may skip MySQL for now and use SQLite, see step 4).
- **VS Code** with the *Python* extension by Microsoft.

### 2. Get the code and open it
```powershell
git clone https://github.com/<your-username>/attachment_system.git
cd attachment_system
code .
```

### 3. Create and activate a virtual environment (VS Code terminal: Ctrl+`)
```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```
If PowerShell refuses to run `activate`, run this once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
In VS Code, choose **Ctrl+Shift+P → Python: Select Interpreter → .venv**.

### 4. Configure the environment
```powershell
copy .env.example .env
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```
Paste the printed key into `SECRET_KEY` in `.env`.

**Option A: MySQL (main database).** Open MySQL Workbench or the MySQL command line as root and run:
```sql
CREATE DATABASE attachment_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'attachment_user'@'localhost' IDENTIFIED BY 'choose-a-strong-password';
GRANT ALL PRIVILEGES ON attachment_db.* TO 'attachment_user'@'localhost';
-- Needed only for running tests (Django creates a test_attachment_db database):
GRANT ALL PRIVILEGES ON test_attachment_db.* TO 'attachment_user'@'localhost';
FLUSH PRIVILEGES;
```
Then set `DB_ENGINE=mysql`, `DB_PASSWORD=...` and `DB_HOST=localhost` in `.env`.

**Option B: SQLite (quick start).** Set `DB_ENGINE=sqlite` in `.env`. Nothing else is needed.

### 5. Create the tables, an administrator and demo data
```powershell
python manage.py migrate
python manage.py createsuperuser     # becomes a "System administrator"
python manage.py seed_demo           # optional: synthetic users and organisations
```

### 6. Run the server
```powershell
python manage.py runserver
```
Open http://127.0.0.1:8000 to see the landing page; click **Login** to sign in. Emails (such as new-account details) are printed in the terminal.
To send **real** emails (e.g. through Gmail), follow [`docs/EMAIL_SETUP.md`](docs/EMAIL_SETUP.md).

### Demo accounts (after `seed_demo`)
Password for all of them: `DemoPass#2026`

| Role | Username |
|---|---|
| System administrator | `admin` |
| Attachment coordinator | `coordinator` |
| Academic supervisor | `dr.kamau`, `dr.achieng` |
| Industry supervisor | `isup.wanjiru`, `isup.otieno`, `isup.hassan` |
| Student | `s13-10001-22` … `s13-10006-21` |

### What the demo data contains
| Student | Situation |
|---|---|
| Brian Kiptoo (`s13-10001-22`) | Placement running with both supervisors. Logbook: week 1 approved, week 2 submitted, week 3 **returned** (overdue), week 4 draft. Industry assessment submitted, academic one in progress |
| Faith Njeri (`s13-10002-22`) | Approved, **no supervisors yet** (try allocating as coordinator) |
| Kevin Omondi (`s13-10003-22`) | Submitted, **waiting for review** (try approving as coordinator) |
| Lucy Chebet (`s11-10004-22`) | Returned for changes (try editing and resubmitting) |
| Samuel Mwangi (`s11-10005-22`) | Draft |
| Diana Wairimu (`s13-10006-21`) | Rejected, so she has no placement |

## How the system works (diagrams)
See [`docs/DAMS_How_The_System_Works.pdf`](docs/DAMS_How_The_System_Works.pdf): 18 pages of flow diagrams with plain-English explanations of every process, from account creation to assessment.

## Before launch
See [`docs/LAUNCH_CHECKLIST.md`](docs/LAUNCH_CHECKLIST.md): SEO, site files (robots.txt, sitemap.xml, llms.txt, security.txt), security headers and deployment steps.

## Defending the project
See [`docs/DEFENCE_NOTES.md`](docs/DEFENCE_NOTES.md): a demo script, every requirement mapped to its code and tests, design decisions and likely panel questions.

## Running the tests
```powershell
python manage.py test
```

## Security features (Increment 1)
- Django password hashing (PBKDF2) and password-strength validators.
- No self-registration (only the office can confirm who is a student or supervisor). New users get an email with
  their username and a **one-time link to set their own password**: passwords are never emailed. Anyone signing in
  with a temporary password **must change it straight away**
- "Forgot your password?" emails a one-time reset link (expires after 24 h, max 5 requests per IP per hour); the page
  never reveals whether an email has an account
  (`core/middleware.py`).
- Automatic logout after 30 minutes of inactivity (`SESSION_IDLE_TIMEOUT_MINUTES`).
- **django-axes**: 5 failed logins for the same username and IP address lock that combination for 15 minutes.
- Role checks on every view (`core/permissions.py`). The wrong role gets a friendly 403 page.
- CSRF protection on all forms. Logout is POST-only.
- Audit log of logins, failed logins and account changes (`core/audit.py`).
- Production settings from `.env`: `DEBUG=False`, `ALLOWED_HOSTS`, and `SECURE_SSL=True` for HTTPS-only,
  secure cookies and HSTS.

## Workflow and file-upload rules (Increment 2)
- **Applications:** draft → submitted → approved / returned / rejected. A student may have several applications
  under review (or approved) at the same time. A returned application can be edited
  and resubmitted; approved and rejected are final. The allowed moves are listed once, in
  `applications/services.py` (`ALLOWED_TRANSITIONS`). Approving creates the placement in the **same
  database transaction**.
- **Documents:** only PDF, JPG, PNG and DOCX, up to 5 MB. The extension, the browser's content type and the
  file's first bytes (its "magic number") must all agree (`core/validators.py`). Files are saved with random
  names in `media/`, which has **no public URL**. Downloads go through a view that checks permissions.
- **Who sees what:** `placements_visible_to()` and `documents_visible_to()` are the only places that decide
  access. Students see their own records, supervisors see only placements they are *currently* allocated to,
  and coordinators see everything. Anything else returns 404.
- **Notifications:** `notify()` stores an in-app message and sends an email (printed in the terminal by
  default) on application status changes, document verification and supervisor allocation.

## Logbooks, assessments and reports (Increment 3)
- **Logbook:** draft → submitted → approved / returned. Returned entries can be fixed and resubmitted;
  approved entries are **locked**. One entry per week (database constraint). Students can only write entries
  for weeks that have started, and only while the placement is active. Only the student's *current* academic or
  industry supervisor can review.
- **Overdue weeks:** a week is overdue when its last day plus the grace period (System settings, default 3 days)
  has passed and it has no submitted or approved entry. Students see a reminder on their dashboard;
  supervisors and the coordinator see counts.
- **Assessments:** one per assessor per placement. Marks must be between 0 and each criterion's maximum, the total
  is always calculated by the server, and submission needs every criterion marked. Submitted assessments are
  **locked**. Students see the status only; coordinators see totals in the placement page and report.
- **Assessment criteria** are managed by the administrator. The 8 seeded criteria are marked **[placeholder]**:
  replace them with the department's official criteria. A criterion that has been used cannot change its
  maximum or assessor type (old totals would become wrong); deactivate it instead.
- **Reports** (coordinator and administrator): students without a placement, placements without a supervisor,
  logbook status, assessments completed or missing, and application status counts. Each has filters and
  **Export CSV**. Exported cells starting with `= + - @` are prefixed with `'` so Excel cannot run them as
  formulas (CSV injection).
- **System settings** (administrator): academic year, logbook grace days, and whether applications are open.

## Deploying (summary)
Set `DEBUG=False`, a strong `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`
and `SECURE_SSL=True`, run `python manage.py collectstatic`, and check with
`python manage.py check --deploy`.
