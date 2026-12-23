# DAMS: Digital Attachment Management System

A role-based Django web application for managing university students' industrial
attachment: official introduction letters, verification of placement acceptance
letters, supervisor allocation, documents, weekly logbooks, supervision records,
feedback, assessment, notifications and reports.

Students find their own placements. DAMS does **not** list organisations, take
applications to organisations or match students with them.

> COMP 493 Systems Project. All demo data is **synthetic**: there are no real student records.

## Build status

| Increment | Scope | Status |
|---|---|---|
| 1 | Project setup, accounts and roles, security, organisations, user management, CSV import, audit log, UI theme | ✅ Done |
| 2 | Applications, documents, placements, supervisor allocation, notifications | ✅ Done |
| 3 | Logbooks, feedback, assessments, reports, system settings, final seed data | ✅ Done |
| Revised workflow | Departments and programmes, introduction letter PDF, placement submissions and verification, 7-step student journey, supervision log, announcements, supervisor activity report | ✅ Done |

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
├── organisations/   internal host organisation records (created when a placement is approved)
├── applications/    PlacementSubmission + verification workflow (the app keeps its old folder name)
├── placements/      Placement, SupervisorAllocation (with history), coordinator's student list
├── documents/       IntroductionLetter + PDF (letters.py), Document uploads, protected downloads
├── notifications/   Notification model, notify() (in-app + email), navbar unread count
├── logbooks/        Weekly LogbookEntry + Feedback, review queue, overdue-week rules
├── assessments/     Criteria (admin), one Assessment per assessor, computed totals, locking
├── reports/         Six filtered reports with CSV export (no models)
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
python manage.py seed_demo           # optional: synthetic users, programmes, letters and placements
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
| Student | `s13-10001-22` … `s13-10008-22` (Lucy and Samuel start with `s11-`) |

### What the demo data contains
| Student | Situation |
|---|---|
| Brian Kiptoo (`s13-10001-22`) | **Approved**, attachment running with both supervisors. Logbook: week 1 approved, week 2 submitted, week 3 **returned** (overdue), week 4 draft. A progress report waiting for review, one supervision visit. Industry assessment submitted, academic one in progress |
| Faith Njeri (`s13-10002-22`) | **Approved**, no supervisors yet (try assigning them as coordinator) |
| Kevin Omondi (`s13-10003-22`) | **Placement letter submitted**, waiting for verification (try approving as coordinator) |
| Lucy Chebet (`s11-10004-22`) | **Under verification** |
| Samuel Mwangi (`s11-10005-22`) | **Resubmission required** (try correcting and resubmitting) |
| Diana Wairimu (`s13-10006-21`) | **Rejected**, so she can submit another placement |
| Esther Atieno (`s13-10007-22`) | **Not yet applied for placement**: no introduction letter yet (try generating one) |
| Moses Kibet (`s13-10008-22`) | **Awaiting placement**: has a letter, still looking for an organisation |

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

## The attachment workflow
1. **Account:** the administrator or the attachment coordinator creates accounts (one at a time or by CSV
   import). The coordinator can create students and academic and industry supervisors. Only the
   administrator can create coordinators and administrators, and can make a new administrator a
   **superuser** (full access, including the Django admin site). There is no public sign-up. Each student belongs to a **programme**, and each programme to a **department**.
2. **Introduction letter:** the student generates an official letter as a PDF (`documents/letters.py`). It is
   filled in from the student's record, has a unique reference number (e.g. `DAMS/IL/2026/00042`), an expiry
   date and a signature block. University details and the signatory are set in **System settings**. The
   coordinator can issue a letter for a student and revoke one with a reason.
3. **Independent search:** the student approaches organisations of their choice. DAMS has no organisation list.
4. **Placement submission:** the student types the organisation's details and uploads the acceptance letter.
   An introduction letter is required first, and a student has one open submission at a time.
5. **Verification:** submitted → under verification → approved / rejected / resubmission required. After
   "resubmission required" the student corrects the details or uploads a corrected letter. Rejected and
   approved are final. The allowed moves are listed once, in `applications/services.py`
   (`ALLOWED_TRANSITIONS`). Approving creates the placement and the internal organisation record in the
   **same database transaction**.
6. **Attachment:** the coordinator assigns supervisors. Students write logbooks and upload progress reports
   and the final report. Supervisors review them, record supervision activities and submit assessments.
7. **Completion:** the coordinator marks the placement completed.

The student's dashboard shows these as a 7-step journey (`core/journey.py`). It is worked out from the
records, so it never disagrees with them. The same records give the seven placement statuses, from
"Not yet applied for placement" to "Resubmission required" (`applications.services.attachment_status`).

## File-upload and access rules
- **Documents:** only PDF, JPG, PNG and DOCX, up to 5 MB. The extension, the browser's content type and the
  file's first bytes (its "magic number") must all agree (`core/validators.py`). Files are saved with random
  names in `media/`, which has **no public URL**. Downloads go through a view that checks permissions.
- **Who sees what:** `placements_visible_to()` and `documents_visible_to()` are the only places that decide
  access. Students see their own records, supervisors see only placements they are *currently* allocated to,
  and coordinators see everything. Anything else returns 404.
- **Notifications:** `notify()` stores an in-app message and sends an email (printed in the terminal by
  default) on letters, every placement decision, document verification, supervisor allocation and announcements.
- **Announcements:** the coordinator or administrator writes a title and a message of any length. Each recipient
  gets a notification with the title that opens the full message (bold with `**text**`, line breaks kept), plus
  an email with the full text. Typed HTML is always shown as text, never run.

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
  logbook status, assessments completed or missing, supervisor activity, and placement verification status by
  programme. Each has filters and
  **Export CSV**. Exported cells starting with `= + - @` are prefixed with `'` so Excel cannot run them as
  formulas (CSV injection).
- **System settings** (administrator): academic year, logbook grace days, whether placement submissions are open,
  and the university details and signatory printed on introduction letters.

## Deploying (summary)
Set `DEBUG=False`, a strong `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`
and `SECURE_SSL=True`, run `python manage.py collectstatic`, and check with
`python manage.py check --deploy`.
