# Defence notes: DAMS (Digital Attachment Management System)

COMP 493 Systems Project. These notes link every requirement to the code that implements it and
the test that proves it. References use the form `file:line`.

---

## 1. The system in one paragraph

DAMS is a role-based Django web application that manages a student's industrial attachment from
the introduction letter to the final assessment. The student downloads an official university
**introduction letter** (a PDF filled in from their record), finds a placement **on their own** at
any organisation, and uploads the **acceptance letter** with the placement details. The attachment
coordinator **verifies** it: approve, reject, or ask for a resubmission. Approval creates the
placement, and the coordinator assigns an academic and an industry supervisor. The student then
writes a weekly logbook and uploads progress reports that the supervisors review. Supervisors also
record visits and calls. Finally each supervisor submits an assessment, and the coordinator follows
everything through dashboards and CSV reports. DAMS never lists organisations or matches students
to them. Five roles each see only what they need.

## 2. How the code is organised (the "layers")

```
Browser ──> URL (urls.py) ──> View (views.py) ──> Service (services.py) ──> Model (models.py) ──> MySQL
              thin: read the request,             ALL business rules:        data + database
              check the role, call a service,     state changes, ownership,  constraints
              show a template                     transactions, audit, notify
```

- **Why services?** A rule such as "a student needs an introduction letter before submitting a
  placement" is written once, in `applications/services.py`. It applies to the website, the tests
  and the seed command alike, and can be tested without a browser.
- **Apps:** `accounts` (users, profiles, departments, programmes), `documents` (introduction letters,
  uploads), `applications` (placement submissions and verification), `placements` (placements,
  supervisors, supervision log), `logbooks`, `assessments`, `notifications` (incl. announcements),
  `organisations` (internal host records), `reports`, `landing`, plus a shared `core` (dashboards,
  the student journey, security).
- **Why is the submissions app still called `applications`?** Renaming a Django app renames every
  database table and breaks the migration history. The model was renamed instead
  (`Application` → `PlacementSubmission`) with a migration that keeps all existing data.

## 3. Ten-minute demo script

Run `python manage.py seed_demo` first. Every password is `DemoPass#2026`.

| # | Log in as | Show |
|---|---|---|
| 1 | (wrong password 5 times) | Lockout page: failed logins are throttled |
| 2 | `admin` | Users → Departments and programmes → Settings (university details printed on letters) |
| 3 | `s13-10007-22` (Esther) | Dashboard journey at step 1 → **Generate introduction letter** → download the PDF |
| 4 | `s13-10008-22` (Moses) | Has a letter → **Upload acceptance letter** → try a renamed `.exe` as `.pdf` → rejected → upload a real PDF |
| 5 | `coordinator` | Dashboard → **Verification** → open Moses's submission → open the letter → **Approve** → placement created → assign supervisors |
| 6 | `s11-10005-22` (Samuel) | "Resubmission required" with the coordinator's comment → correct → resubmit |
| 7 | `s13-10001-22` (Brian) | Journey at step 6 → overdue reminder → fix returned week 3 → upload a progress report |
| 8 | `dr.kamau` | Logbooks to review → approve week 3 → **Supervision log** → record a visit → open the assessment |
| 9 | `dr.kamau` | Type Faith's placement URL (`/placements/2/`) → **404**: not his student |
| 10 | `coordinator` | Reports → Supervisor activity / Placement verification → **Export CSV**; send an announcement |

---

## 4. Requirement traceability

### 4.1 Technology stack

| Requirement | Where |
|---|---|
| Python 3.12, Django LTS (5.2) | `requirements.txt` |
| MySQL main DB, SQLite fallback | `config/settings.py:111` (`DB_ENGINE` switch) |
| Secrets from environment / `.env` | `config/settings.py` (top), `.env.example` |
| Django templates, Bootstrap 5, vanilla JS only | `templates/`, `static/js/main.js`, `static/vendor/` (stored locally, so it works offline) |
| PDF letters | ReportLab (pure Python, installs on Windows with `pip`), used only in `documents/letters.py` |
| Django test framework | `*/tests/` (§6) |

### 4.2 Users and roles

| Requirement | Where | Proven by |
|---|---|---|
| Custom user with role + `must_change_password` | `accounts/models.py:39`, roles at `accounts/models.py:21` | `core/tests/test_permissions.py` |
| Departments and programmes; each student belongs to a programme | `accounts/models.py:84`, `accounts/models.py:97` | `accounts/tests/test_academics.py` |
| Student profile (unique reg. no., programme link) | `accounts/models.py:120` | `accounts/tests/test_services.py` |
| No self-registration; admin and coordinator create accounts | `accounts/services.py:117` | `test_student_journey_from_account_to_completion` |
| Coordinator creates students and supervisors only; never coordinators or administrators | `accounts/services.py:110` | `test_coordinator_creates_students_and_academic_supervisors`, `test_coordinator_cannot_create_coordinators_or_administrators` |
| Administrator can make a new administrator a superuser (only administrators can be superusers) | same function | `test_admin_can_create_a_superuser_administrator`, `test_only_administrator_accounts_can_be_superusers` |
| CSV bulk import (programme by code or name) | `accounts/services.py:220` | `test_one_bad_row_means_nothing_is_imported` |
| Temporary password + forced change | `core/middleware.py` (`ForcePasswordChangeMiddleware`) | `test_user_with_temporary_password_is_redirected` |
| A dashboard per role | `core/views.py` (`dashboard_*`) | `test_dashboard_redirects_to_role_dashboard` |

### 4.3 Data model

| Entity | Model | Notes |
|---|---|---|
| User, StudentProfile, IndustrySupervisorProfile | `accounts/models.py` | |
| **Department, Programme** | `accounts/models.py:84` | `PROTECT`: cannot delete while in use |
| **IntroductionLetter** | `documents/models.py:103` | Unique reference; student details **copied** at issue; revocable |
| **PlacementSubmission** (was Application) | `applications/models.py:45` | Organisation details typed by the student; links to the letter used; end-after-start DB check |
| Document (exactly one of submission/placement, DB check) | `documents/models.py:45` | The acceptance letter is a Document linked to its submission |
| Organisation (internal record) | `organisations/models.py` | Created/matched **on approval**; students never choose from it |
| Placement (one-to-one with the approved submission) | `placements/models.py:25` | |
| SupervisorAllocation (history via `is_active`) | `placements/models.py:77` | |
| **SupervisionActivity** | `placements/models.py:105` | Visits, online meetings, calls |
| LogbookEntry (one per week, DB unique) + Feedback | `logbooks/models.py` | |
| AssessmentCriterion, Assessment, AssessmentScore | `assessments/models.py` | |
| Notification (also used for announcements), AuditLog, SystemSettings | `notifications/models.py`, `core/models.py` | |

**The chain the brief asks for:** Student → IntroductionLetter → PlacementSubmission
(`introduction_letter` FK) → acceptance letter Document (`submission` FK) → verification decision
(`status`, `decided_by`, `decided_at`, `coordinator_comment`) → Placement (`submission` one-to-one)
→ allocations, logbooks, documents, supervision activities, assessments (all FK to Placement).

**Tables I did not add, on purpose:** progress reports, assessment forms and final reports are
Document types (one upload table, one set of security checks); announcements are Notifications;
"university supervisors" are Users with a supervisor role; "supervisor assignments" are the
existing SupervisorAllocation rows.

### 4.4 Workflows, enforced in services

| Workflow | Rule table / function | Proven by |
|---|---|---|
| Introduction letter: one valid letter per student; reissued only after revoke/expiry | `documents/letters.py:52` | `documents/tests/test_letters.py` |
| Letter details come from the record and never change afterwards | same function (snapshot fields) | `test_letter_does_not_change_when_the_profile_changes` |
| Placement submission needs a letter first; one open submission at a time | `applications/services.py:91` | `test_introduction_letter_is_required_first`, `test_only_one_open_submission_at_a_time` |
| submitted → under verification → approved / rejected / resubmission required | `applications/services.py:31` | `applications/tests/test_workflow.py` |
| Resubmission: correct details and/or upload a corrected letter; old letter kept | `applications/services.py:123` | `test_resubmission_required_then_correct_and_resubmit` |
| **Approval creates the placement and the organisation record in one transaction** | `applications/services.py:169` | `test_approval_is_rolled_back_if_placement_creation_fails` |
| The seven placement statuses | `applications/services.py:234` | `test_all_seven_statuses` |
| The 7-step student journey | `core/journey.py:28` | `core/tests/test_journey.py` |
| Supervision activities: only current supervisors, no future dates | `placements/services.py:96` | `placements/tests/test_supervision.py` |
| Supervisors review progress reports of their own students | `documents/services.py:91` | `test_allocated_supervisor_reviews_progress_reports_but_others_cannot` |
| Logbook draft → submitted → approved / returned; approved is locked | `logbooks/services.py` | `logbooks/tests/test_logbook.py` |
| One assessment per assessor per placement; locked after submit; total calculated | `assessments/services.py` | `assessments/tests/test_assessment.py` |
| **Whole journey through the website** | | `core/tests/test_full_workflow.py` |

### 4.5 Notifications

| Event | Sent from |
|---|---|
| Letter issued by the coordinator / revoked | `documents/letters.py` |
| Placement submitted / under verification / approved / rejected / resubmission required | `applications/services.py` |
| Document verified / rejected | `documents/services.py` |
| Supervisors allocated; supervision activity recorded | `placements/services.py` |
| Logbook submitted / approved / returned / commented; assessment submitted | `logbooks/services.py`, `assessments/services.py` |
| Announcements to students, placed students, supervisors or everyone | `notifications/services.py:77` |

`notify()` saves an in-app notification and sends an email after the database commit.

### 4.6 Security (mandatory section)

| Requirement | How it is done | Proven by |
|---|---|---|
| Password hashing (PBKDF2) + strength rules, session timeout, login throttling (django-axes) | `config/settings.py` | `accounts/tests/test_auth.py` |
| RBAC on every view | `@role_required` / `RoleRequiredMixin` (`core/permissions.py`) | `test_each_role_only_reaches_its_own_pages` (every role × every page) |
| Object-level checks (guessed URL → 404) | `placements_visible_to`, `documents_visible_to`, `letters_visible_to`, submissions filtered by `student=request.user` | `applications/tests/test_object_access.py`, `test_who_can_download_a_letter` |
| Uploads: PDF/JPG/PNG/DOCX, ≤ 5 MB, extension + content type + **magic bytes**; random names; no public URL | `core/validators.py`, `documents/models.py` | `documents/tests/test_uploads.py`, `test_form_rejects_a_disguised_file` |
| PDF letters cannot be broken by names containing `<` or `&` | Text is escaped before ReportLab reads it (`documents/letters.py:132`) | `test_pdf_is_built_and_names_with_markup_characters_do_not_break_it` |
| Students cannot type what the university says about them | Letter details come from the record, not a form | `test_letter_copies_details_from_the_student_record` |
| Race conditions | `select_for_update()` before status changes and before issuing a letter | `test_cannot_approve_twice`, `test_generating_again_returns_the_same_valid_letter` |
| CSRF, POST-only actions, CSP, open-redirect and CSV-injection protection, audit log | as before (`core/middleware.py`, `notifications/views.py`, `reports/csv_export.py`, `core/audit.py`) | `landing/tests/test_seo.py`, `reports/tests/test_reports.py` |
| Passwords never emailed: one-time links | `accounts/services.py` | `accounts/tests/test_password_reset.py` |

### 4.7 Frontend

| Requirement | Where |
|---|---|
| Student journey tracker (7 steps, progress bar, next action) | `templates/partials/_journey.html`, `core/journey.py` |
| Verification dashboard: waiting first, oldest first, status tabs | `templates/submissions/review_list.html` |
| Role-aware menu: open on laptops, ☰ on phones | `templates/base.html` |
| Responsive, accessible, WCAG AA colours, reduced motion | `static/css/style.css` |

### 4.8 Reports (coordinator and administrator)

| Report | Query |
|---|---|
| Students without a placement (with their attachment status) | `reports/services.py:27` |
| Placements without a supervisor | `reports/services.py:43` |
| Logbook submission status | `reports/services.py:60` |
| Assessments completed or missing | `reports/services.py:74` |
| Placement verification status by programme | `reports/services.py:91` |
| Supervisor activity | `reports/services.py:109` |

---

## 5. Design decisions: "Why did you…?"

| Question | Answer |
|---|---|
| …remove the organisation list? | Real students find their own placements. Listing organisations would make the university look responsible for where students apply, and the list would always be out of date. DAMS manages what the university is responsible for: the letter, verification, supervision and assessment. |
| …still keep an Organisation table? | Industry supervisors belong to an organisation, and reports group by organisation. The record is created automatically when a placement is approved, matched by name so the same company is not stored twice. Students never see or choose from it. |
| …copy the student's details onto the letter? | A letter that was handed to a company must never change. If the student moves to year 4, the old letter still says year 3, as it did on the day it was issued. |
| …rebuild the PDF on each download instead of saving a file? | The database record is the single source of truth, so the PDF always matches it, and there is no stored file to protect or lose. |
| …require the letter before a placement submission? | It keeps the journey in order and links every placement to the letter used to find it. The coordinator can issue a letter for a student who cannot. |
| …allow only one open submission at a time? | A student does one attachment. Several open submissions would let a student hold two placements. After a rejection they can submit again. |
| …store progress reports as Documents instead of a new table? | One upload table means one set of security checks (type, size, magic bytes, random names, protected downloads). |
| …return 404 rather than 403 for other people's records? | A 403 confirms the record exists. A 404 reveals nothing. |
| …put rules in services instead of views or models? | Views stay short. Each rule lives in one place and is used by the website, the seed command and the tests alike. |
| …stop the coordinator from creating coordinators or administrators? | Nobody should be able to give an account more power than their own. Only the system administrator creates staff with system-wide rights, and only an administrator can be a superuser. |
| …not allow self-registration? | Anyone could claim to be a student or, worse, a supervisor who marks students. Only the office can confirm who is enrolled and who works where. |

## 6. Tests

| Area | File |
|---|---|
| Role permissions (every role × every page) | `core/tests/test_permissions.py` |
| Whole journey from account to completion; no organisation list for students | `core/tests/test_full_workflow.py` |
| Student journey tracker | `core/tests/test_journey.py` |
| Introduction letters (issue, snapshot, revoke, PDF, access) | `documents/tests/test_letters.py` |
| Placement submissions and verification | `applications/tests/test_workflow.py` |
| Object-level access between two students | `applications/tests/test_object_access.py` |
| Departments and programmes | `accounts/tests/test_academics.py` |
| Supervision activities | `placements/tests/test_supervision.py` |
| File uploads, downloads, document review | `documents/tests/test_uploads.py` |
| Login, lockout, password reset, CSV import, phone numbers | `accounts/tests/`, `core/tests/test_phone.py` |
| Supervisor allocation, logbooks, assessments, reports, notifications and announcements, settings, landing page, SEO | the `tests/` folder of each app |

Run them with `python manage.py test`. Total: 215 tests, all passing.

## 7. Likely panel questions

**"Why doesn't DAMS let students apply to companies?"**
Because that is not the university's job. Students apply wherever they choose, outside the system.
DAMS starts with the university's own document, the introduction letter, and takes over again once
an organisation has accepted the student.

**"How do you know an acceptance letter is genuine?"**
The coordinator opens the uploaded letter, checks that it matches the details the student typed
(organisation, department, dates) and can contact the organisation. Only then is it approved. If
something is wrong, they ask for a resubmission with a comment, or reject it with a reason.

**"How can an organisation check that an introduction letter is real?"**
Every letter has a unique reference number stored in DAMS, and the footer tells the organisation to
quote it to the university's email. The coordinator can find it in the letter register in seconds.

**"What happens if the server crashes halfway through approving?"**
Approval, the organisation record, the placement and the letter's "verified" status are saved in one
database transaction. Either all are saved or none. A test forces a failure to prove it.

**"How do you stop a student from seeing another student's records?"**
Every look-up is filtered to the user (`student=request.user`, `placements_visible_to`,
`letters_visible_to`). Another student's id is not in the results, so Django returns 404.

**"Where are the seven statuses stored?"**
Five are stored on the submission. "Not yet applied" and "Awaiting placement" are worked out from
whether a letter or submission exists, so they can never disagree with the data.

**"Is the data real?"**
No. All seed data is synthetic, including the demo university name on the letters.

## 8. Known limitations and future work (be honest)

- **University details on letters are settings.** Before real use, the administrator must enter the
  real university name, address and signatory in System settings.
- **The signature is a printed name and line, not a digital signature.** A real deployment could add
  a scanned signature image or a cryptographic signature.
- **Overdue counts are computed in Python** per placement: fine for a department, cached at scale.
- **There is no weighting between academic and industry marks.** Both totals are shown separately.
- **Placeholder assessment criteria** must be replaced with the department's official criteria.
- **Out of scope by design:** AI, GPS, payments, mobile apps, SMS, links to university/NITA systems,
  WebSockets, and any listing of or matching to organisations.
