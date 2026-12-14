# Defence notes: DAMS (Digital Attachment Management System)

COMP 493 Systems Project. These notes link every requirement in the project brief to the code
that implements it and the test that proves it. References use the form `file:line`.

---

## 1. The system in one paragraph

DAMS is a role-based Django web application that manages a student's industrial
attachment from start to finish. A student applies to an organisation and uploads letters. The
attachment coordinator approves the application, which creates a placement, and allocates an
academic and an industry supervisor. The student then writes a weekly logbook that the
supervisors review. Finally, each supervisor submits an assessment, and the coordinator follows
progress through dashboards and CSV reports. Five roles each see only what they need.

## 2. How the code is organised (the "layers")

```
Browser ──> URL (urls.py) ──> View (views.py) ──> Service (services.py) ──> Model (models.py) ──> MySQL
              thin: read the request,             ALL business rules:        data + database
              check the role, call a service,     state changes, ownership,  constraints
              show a template                     transactions, audit, notify
```

- **Why services?** A rule such as "an approved logbook entry cannot change" is written once in
  `logbooks/services.py`. It applies to the website, the tests and the seed command alike,
  and can be tested without a browser.
- **Apps:** `accounts`, `organisations`, `applications`, `documents`, `placements`, `logbooks`,
  `assessments`, `notifications`, `reports`, plus a shared `core`.

## 3. Ten-minute demo script

Run `python manage.py seed_demo` first. Every password is `DemoPass#2026`.

| # | Log in as | Show |
|---|---|---|
| 1 | (wrong password 5 times) | Lockout page: failed logins are throttled |
| 2 | `admin` | Dashboard → Users → create a student → temporary password shown once |
| 3 | that new student | Forced to change the password before anything else |
| 4 | `s13-10003-22` (Kevin) | Application page → try uploading a renamed `.exe` as `.pdf` → rejected |
| 5 | `coordinator` | Dashboard counts → review Kevin's application → **Approve** → placement created → allocate supervisors |
| 6 | `s13-10001-22` (Brian) | Overdue reminder → logbook → fix returned week 3 → resubmit |
| 7 | `dr.kamau` | "Logbooks to review" → approve week 3 → open the assessment → live total → save draft |
| 8 | `dr.kamau` | Type Faith's placement URL (`/placements/2/`) → **404**: not his student |
| 9 | `coordinator` | Reports → Logbook status → **Export CSV** |
| 10 | `admin` | Audit log: every step above is recorded |

---

## 4. Requirement traceability

### 4.1 Technology stack

| Requirement | Where |
|---|---|
| Python 3.12, Django LTS (5.2) | `requirements.txt` |
| MySQL main DB, SQLite fallback | `config/settings.py:113` (`DB_ENGINE` switch) |
| Secrets from environment / `.env` | `config/settings.py` (top), `.env.example`; missing `SECRET_KEY` with `DEBUG=False` stops start-up (`config/settings.py:38`) |
| Django templates, Bootstrap 5, vanilla JS only | `templates/`, `static/js/main.js`, `static/vendor/` (stored locally, so it works offline) |
| Django test framework | `*/tests/` (160 tests, see §6) |

### 4.2 Users and roles

| Requirement | Where | Proven by |
|---|---|---|
| Custom user with role + `must_change_password` | `accounts/models.py:37` (`User`), roles at `accounts/models.py:19` | `core/tests/test_permissions.py` |
| Student profile (unique reg. no.) | `accounts/models.py:88` | `accounts/tests/test_services.py` |
| Industry supervisor profile | `accounts/models.py:106` | `placements/tests/test_allocation.py` |
| No self-registration; admin/coordinator create accounts | `accounts/services.py:109` (`create_user`) | `test_coordinator_can_only_create_industry_supervisors` |
| CSV bulk import | `accounts/services.py:206` (all-or-nothing) | `test_one_bad_row_means_nothing_is_imported` |
| Temporary password + forced change | `accounts/services.py:36`, `core/middleware.py:15` | `test_user_with_temporary_password_is_redirected`, `test_changing_password_clears_the_flag` |
| Deactivate instead of delete | `accounts/services.py:162` | `test_admin_cannot_deactivate_self`, `test_inactive_user_cannot_log_in` |
| A dashboard per role | `core/views.py` (`dashboard_*`), `templates/core/` | `test_dashboard_redirects_to_role_dashboard` |

### 4.3 Data model

| Brief entity | Model |
|---|---|
| Organisation | `organisations/models.py` |
| Application (+ end-after-start DB check) | `applications/models.py:26` |
| Placement (one-to-one with application) | `placements/models.py:24` |
| SupervisorAllocation (history via `is_active`) | `placements/models.py:71` |
| Document (exactly one of application/placement, DB check) | `documents/models.py`, constraint at line 70 |
| LogbookEntry (one per week, DB unique) | `logbooks/models.py:26`, constraint at line 44 |
| Feedback | `logbooks/models.py:68` |
| AssessmentCriterion (placeholders seeded) | `assessments/models.py:25`, `assessments/migrations/0002_placeholder_criteria.py` |
| Assessment / AssessmentScore (one per assessor per placement) | `assessments/models.py:42` / `:69`, constraint at line 55 |
| Notification | `notifications/models.py` |
| AuditLog | `core/models.py:23` |
| (extra) SystemSettings, a single row | `core/models.py:50` |

### 4.4 Workflows, enforced in services

| Workflow | Rule table / function | Proven by |
|---|---|---|
| Application draft → submitted → approved / returned / rejected | `applications/services.py:26` (`ALLOWED_TRANSITIONS`) | `applications/tests/test_workflow.py` (18 tests) |
| Returned application can be edited and resubmitted | same table | `test_return_then_edit_and_resubmit` |
| **Approval creates the placement inside one transaction** | `applications/services.py:104` (`@transaction.atomic`) | `test_approval_is_rolled_back_if_placement_creation_fails` |
| Several applications may be open at once (changed at your request) | `applications/services.py:70` | `test_student_can_submit_several_applications` |
| Logbook draft → submitted → approved / returned; approved is locked | `logbooks/services.py:26` | `test_approved_entry_is_locked`, `test_returned_entry_can_be_resubmitted` |
| Only current supervisors review | `logbooks/services.py:58` (`can_review`) | `test_only_current_supervisors_can_review` |
| One assessment per assessor per placement; locked after submit | DB constraint + `assessments/services.py:67` | `test_one_assessment_per_assessor_per_placement`, `test_locked_after_submission` |
| Assessment total calculated, not typed | `assessments/services.py:61` | `test_calculate_total`, `test_total_is_calculated_from_scores` |
| Overdue-logbook reminder | `logbooks/services.py:96` (`missing_weeks`) | `test_overdue_weeks`, `test_grace_days_come_from_system_settings` |

### 4.5 Notifications

| Event | Sent from |
|---|---|
| Application submitted / approved / returned / rejected | `applications/services.py` |
| Document verified / rejected | `documents/services.py:92` |
| Supervisor allocated (student, both supervisors, replaced supervisor) | `placements/services.py:39` |
| Logbook submitted / approved / returned / commented | `logbooks/services.py` |
| Assessment submitted (student + coordinators) | `assessments/services.py:67` |

`notify()` is at `notifications/services.py:33`. It saves an in-app notification and sends an
email after the database commit (console backend by default, `config/settings.py:229`). The
unread count in the navbar comes from `notifications/context_processors.py:4`.

### 4.6 Security (mandatory section)

| Requirement | How it is done | Where | Proven by |
|---|---|---|---|
| Default password hashing (PBKDF2) + strength rules | Hashers not overridden; validators set | `config/settings.py:159` | `test_create_student_with_profile_and_temporary_password` (stored value ≠ password) |
| Session timeout after inactivity | 30 min, renewed every request | `config/settings.py:184–185` | `test_idle_timeout_settings` |
| Limit failed logins | django-axes: 5 failures per username + IP → 15 min lock | `config/settings.py:173–175` | `test_account_is_locked_after_five_failures` |
| RBAC on every view | `@role_required` / `RoleRequiredMixin` | `core/permissions.py:29`, `:46` | `test_each_role_only_reaches_its_own_pages` (every role × every page) |
| Object-level checks (guessed URL → 403/404) | Querysets filtered by owner/allocation | `placements/services.py:17`, `documents/services.py:23`, `logbooks/services.py` | `applications/tests/test_object_access.py`, `test_other_student_and_other_supervisor_get_404`, `test_replaced_supervisor_loses_access` |
| CSRF on all forms | Django middleware on; every form has `{% csrf_token %}`; logout is POST-only | `config/settings.py` MIDDLEWARE | `test_logout_requires_post`, `test_post_only_actions_reject_get` |
| ORM only, no raw SQL | No `raw()` / `cursor()` anywhere | (search the code) | n/a |
| Never mark user input safe | Only developer-written help text uses `|safe` | `templates/partials/_field.html` (commented) | n/a |
| Uploads: PDF/JPG/PNG/DOCX, ≤ 5 MB, extension + content type + **magic bytes** | `validate_document_upload` | `core/validators.py:77`, `:64` | `documents/tests/test_uploads.py` (14 tests incl. `test_rejects_disguised_content`) |
| Random file names | `uuid4` name | `documents/models.py:34` | `test_valid_upload_is_saved_with_a_random_name` |
| Files in MEDIA_ROOT, no public URL, permission-checked download | No media URL in `config/urls.py`; download view | `config/settings.py:222`, `documents/views.py:65` | `test_media_files_have_no_public_url`, `test_download_permissions_for_each_role` |
| Production settings from env | `DEBUG`, `ALLOWED_HOSTS`, secure/HttpOnly cookies, HSTS, SSL redirect | `config/settings.py:196` | `python manage.py check --deploy` |
| Audit log: logins, status changes, assessments | Signals + `log_action()` | `core/audit.py:29`, `:52` | `test_successful_login_is_audited`, `test_failed_login_is_audited` |
| Passwords are never emailed: welcome and reset emails carry a **one-time link** that expires (24 h) | Django's password-reset tokens | `accounts/services.py:70`, `accounts/views.py:72` | `test_known_email_gets_a_link_not_a_password`, `test_new_account_email_has_a_set_password_link_and_no_password`, `test_expired_link_is_refused` |
| Reset page and login errors never reveal which accounts exist | Same message and page for known/unknown emails; one login error for every failure | `accounts/forms.py` (`LoginForm`) | `test_unknown_email_looks_the_same_and_sends_nothing`, `test_error_message_does_not_reveal_which_part_was_wrong` |
| Reset emails rate-limited (5 per IP per hour) | Cache counter | `accounts/services.py:92` | `test_reset_requests_are_rate_limited_per_ip` |
| Friendly 403 / 404 / 500 pages | `templates/403.html`, `404.html`, `500.html` (stand-alone) | n/a | n/a |
| **Extra:** race conditions | Rows locked with `select_for_update()` before status changes | e.g. `applications/services.py:46` | `test_cannot_approve_twice` |
| **Extra:** open-redirect protection | Notification links must be on this site | `notifications/views.py:33` | `test_external_links_are_not_followed` |
| **Extra:** Content-Security-Policy + Permissions-Policy | No inline scripts, so only this site's files can run | `core/middleware.py` (`SecurityHeadersMiddleware`) | `test_headers_on_every_response`, `test_no_inline_scripts_or_event_handlers` |
| **Extra:** CSV injection | Cells starting with `= + - @` get a leading `'` | `reports/csv_export.py:18` | `test_formula_cells_are_neutralised` |

### 4.7 Frontend

| Requirement | Where |
|---|---|
| Shared responsive `base.html`, role-aware navbar, messages | `templates/base.html` |
| Pagination | `templates/partials/_pagination.html` (keeps filters via `query_replace` tag) |
| Bootstrap-styled forms with labels and errors | `core/forms.py` (`BootstrapFormMixin`), `templates/partials/_field.html` |
| Search and filters on tables | Every list view (`get_queryset` reads `q`, `status`, …) |
| Accessibility | Skip link, `<label>` on every input, `aria-label` on icon buttons, focus ring, WCAG AA colours, reduced-motion support (`static/css/style.css`) |
| Colour system with one job per colour: **navy = brand surfaces**, **royal blue = actions**, **cyan = accent**, **green = success**, **amber = needs attention**, off-white/slate = content. Every pair checked for WCAG AA contrast | `static/css/style.css` (header comment) |
| Public landing page at `/` (hero with a live-looking dashboard preview, features, how it works, why DAMS, CTA, footer); content in `landing/content.py`, one template per section, Lucide icons and Inter font stored locally | `landing/`, `templates/landing/`, `static/css/landing.css`, `static/js/landing.js` |
| Sign-in page: form on the first screen on phones, show/hide password, Caps Lock warning, no double submit, 48 px touch targets, `autocomplete` hints | `templates/accounts/login.html`, `static/js/main.js` |
| Subtle animation (anime.js fade-in, count-up), switched off for reduced-motion users | `static/js/main.js` |
| No university branding | Neutral name "DAMS", own SVG logo (`templates/partials/_logo.html`) |

### 4.8 Reports (coordinator and administrator)

| Report | Query |
|---|---|
| Students without a placement | `reports/services.py:26` |
| Placements without a supervisor | `reports/services.py:43` |
| Logbook submission status | `reports/services.py:60` |
| Assessments completed or missing | `reports/services.py:74` |
| Application status counts | `reports/services.py:91` |

The same `(header, rows)` feeds both the screen and the CSV, so they always match. Each export
is written to the audit log.

### 4.9 Code quality and deliverables

`requirements.txt` · `.gitignore` · `.env.example` · `README.md` (Windows + VS Code setup) ·
`core/management/commands/seed_demo.py` (synthetic data only) · PEP 8 names, docstrings, and
comments that explain *why*.

---

## 5. Design decisions: "Why did you…?"

| Question | Answer |
|---|---|
| …use django-axes instead of your own throttle? | It is widely used and tested. Writing my own lockout logic would add security-critical code that I would have to prove correct myself. |
| …check magic bytes instead of trusting the content type? | The browser sends the content type, so an attacker can set it to anything. The first bytes of the file show what it really is. I read them with the standard library because `python-magic` is hard to install on Windows. |
| …return 404 rather than 403 for other people's records? | A 403 confirms the record exists. A 404 reveals nothing, so a student can't even learn that application #7 exists. |
| …put rules in services instead of views or models? | Views stay short. Each rule lives in one place and is used by the website, the seed command and the tests alike, and can be tested without a browser. |
| …keep allocation history instead of updating one row? | It shows who supervised a student and when, which matters if a supervisor changes mid-attachment. |
| …not use a database constraint for "one active allocation"? | MySQL does not support partial ("only where active") unique constraints. I lock the placement row inside a transaction instead (`placements/services.py:46`). |
| …calculate the assessment total on the server? | A typed or browser-calculated total could disagree with the marks or be tampered with. The browser total is only a preview. |
| …lock assessments and approved logbooks? | It keeps the record trustworthy for grading and appeals. |
| …deactivate accounts instead of deleting them? | Deleting would break the history: applications, logbooks and audit entries. `on_delete=PROTECT` enforces this. |
| …store front-end libraries locally? | The demo works without internet, and no third-party CDN can change the code we serve. |
| …not allow self-registration? | Anyone could create an account and claim to be a student or, worse, a supervisor who marks students. Only the office can confirm who is enrolled and who works where. It is also a rule in the brief. |
| …email a link instead of a password? | Email sits unencrypted in inboxes and gets forwarded. A link works once, expires, and the password is never written down anywhere. |
| …make students see assessment status but not marks? | The brief says "assessment status". Releasing marks is a departmental decision outside the scope. |

## 6. Test summary (160 tests, all passing)

| Area | File | Tests |
|---|---|---|
| Role permissions (every role × every page) | `core/tests/test_permissions.py` | 6 (150 sub-checks: 25 pages × 5 roles + anonymous) |
| Login, lockout, forced password change, audit | `accounts/tests/test_auth.py` | 7 |
| Forgotten password, welcome email (sent / failed / printed), login messages | `accounts/tests/test_password_reset.py` | 13 |
| Kenyan phone numbers (07/01 mobiles, landlines, spaces, +254) | `core/tests/test_phone.py` | 5 |
| Account creation, CSV import | `accounts/tests/test_services.py` | 10 |
| Application transitions | `applications/tests/test_workflow.py` | 18 |
| Object-level access between two students | `applications/tests/test_object_access.py` | 4 |
| File-upload validation and downloads | `documents/tests/test_uploads.py` | 14 |
| Supervisor allocation and access | `placements/tests/test_allocation.py` | 8 |
| Logbook transitions, weeks, overdue, access | `logbooks/tests/test_logbook.py` | 17 |
| Assessment totals, limits, locking, criteria | `assessments/tests/test_assessment.py` | 13 |
| Reports, CSV export, CSV safety | `reports/tests/test_reports.py` | 9 |
| Notifications | `notifications/tests/test_notifications.py` | 7 |
| Organisations | `organisations/tests/test_organisations.py` | 4 |
| System settings | `core/tests/test_settings.py` | 3 |
| Landing page (public, links, one h1, icons exist, no external files, cache-busting) | `landing/tests/test_landing.py` | 10 |
| Launch checklist: robots, sitemap, llms.txt, security.txt, SEO tags, noindex, CSP, error pages | `landing/tests/test_seo.py` | 12 |

Run them with `python manage.py test`.

## 7. Likely panel questions

**"How do you stop a student from seeing another student's logbook?"**
Every look-up goes through `placements_visible_to(user)` (`placements/services.py:17`), which
filters to the student's own placements. Another student's id is simply not in the results, so
Django returns 404. Tested in `applications/tests/test_object_access.py`.

**"What happens if the server crashes halfway through approving an application?"**
The approval and the new placement are saved in one database transaction. Either both are saved
or neither is. A test forces a failure and checks the application is still "Submitted".

**"What if two coordinators click Approve at the same moment?"**
`select_for_update()` locks the row. The second request waits, then sees the application is
already approved, and the transition table refuses it.

**"Can a supervisor change marks after submitting?"**
No. `save_assessment` refuses when `is_submitted` is true, and the page switches to read-only.

**"How is a logbook week 'overdue'?"**
The week's last day plus the grace days (an admin setting, default 3) has passed and there is no
submitted or approved entry. One function computes this for the dashboards and the report.

**"Why does 'Get Started' go to the sign-in page?"**
There is no public registration by design: the attachment office creates accounts and users set
their own password from an emailed link. So the honest "get started" step is signing in, and the
page says that accounts are issued by the attachment office.

**"Why not React?"**
The brief requires server-rendered Django templates. The animated effects are written in plain
CSS and vanilla JavaScript, with anime.js, which needs no framework.

**"Why can't students register themselves?"**
Self-registration would let anyone claim a role. A fake "industry supervisor" could approve
logbooks and give marks. Accounts are created by the office, which can verify identity. Users then
set their own password through a one-time email link, so nobody has to type or send passwords.

**"Is the data real?"**
No. All seed data is synthetic, and the footer says so.

## 8. Known limitations and future work (be honest)

- **Overdue counts are computed in Python** for each placement. This is fine for a department,
  but for thousands of placements I would precompute or cache them.
- **There is no weighting between academic and industry marks.** The brief gives none, so both
  totals are shown separately.
- **Placeholder criteria** must be replaced with the department's official criteria before real use.
- **Email uses the console backend by default.** Real SMTP needs settings in `.env`.
- **Uploaded files are stored on the server's disk.** For several servers I would move them to
  private object storage.
- **Out of scope by design:** AI, GPS, payments, mobile apps, SMS, links to university/NITA
  systems, and WebSockets.
