"""
Text shown on the landing page.

Kept here, separate from the HTML, so wording can be changed without touching
the layout. Every "icon" is the name of a Lucide icon in static/img/icons.svg.
"""

NAV_LINKS = [
    ("Home", "top"),
    ("About", "about"),
    ("Features", "features"),
    ("How it works", "how-it-works"),
    ("Contact", "contact"),
]

HERO_POINTS = ["Role-based access", "Secure document storage", "Works on any device"]

AUDIENCES = [
    ("graduation-cap", "Students"),
    ("user-check", "University supervisors"),
    ("building-2", "Host organisations"),
    ("briefcase", "Attachment coordinators"),
]

VALUES = [
    {"icon": "workflow", "title": "Simplified attachment processes",
     "text": "Introduction letters, placement verification and supervision follow one clear digital workflow."},
    {"icon": "folder-open", "title": "Centralised documentation",
     "text": "Letters, logbooks and reports live in one secure place, not in scattered files."},
    {"icon": "activity", "title": "Real-time progress tracking",
     "text": "See every student's letter, placement verification and logbook status as it changes."},
    {"icon": "messages-square", "title": "Improved communication",
     "text": "Feedback and notifications reach the right person at the right moment."},
]

FEATURES = [
    {"icon": "graduation-cap", "title": "Student management",
     "points": ["Student profiles, programmes and departments", "A clear seven-step attachment journey"]},
    {"icon": "building-2", "title": "Placement verification",
     "points": ["Official introduction letters as PDF", "Acceptance letters verified by the university"]},
    {"icon": "user-check", "title": "Supervisor management",
     "points": ["Assign university supervisors", "Record supervision visits and monitor progress"]},
    {"icon": "files", "title": "Document management",
     "points": ["Letters, progress reports and final reports in one place", "Digital weekly logbooks"]},
    {"icon": "chart-line", "title": "Progress monitoring",
     "points": ["Track attachment progress", "View assessment and completion status"]},
    {"icon": "messages-square", "title": "Communication",
     "points": ["Timely notifications for every update",
                "Connect students, supervisors and organisations"]},
]

STEPS = [
    {"icon": "file-text", "title": "Introduction letter",
     "text": "Students sign in and download an official university introduction letter, filled in from their record."},
    {"icon": "send", "title": "Independent search and acceptance",
     "text": "Students approach organisations of their choice, then upload the acceptance letter they receive."},
    {"icon": "handshake", "title": "Verification and supervision",
     "text": "The university verifies the placement and assigns academic and industry supervisors."},
    {"icon": "award", "title": "Assessment and completion",
     "text": "Weekly logbooks are reviewed, supervisors submit assessments and the attachment is completed."},
]

WHY = [
    {"icon": "file-minus", "title": "Reduced paperwork",
     "text": "Forms, letters and logbooks move online."},
    {"icon": "network", "title": "Better coordination",
     "text": "Coordinators see every placement waiting for verification at a glance."},
    {"icon": "eye", "title": "Improved transparency",
     "text": "Students always know which step of their attachment they are on."},
    {"icon": "folder-search", "title": "Easier document access",
     "text": "Authorised users find any document in seconds."},
    {"icon": "gauge", "title": "Efficient monitoring",
     "text": "Overdue logbooks and missing assessments are flagged automatically."},
    {"icon": "users-round", "title": "Better collaboration",
     "text": "Students and supervisors share feedback in one place."},
]

# Qualitative before/after comparison (no invented statistics).
COMPARISON = [
    ("Weekly logbooks", "Paper books signed by hand", "Submitted online and reviewed in the app"),
    ("Documents", "Photocopies in office files", "Stored securely and found in seconds"),
    ("Supervisor feedback", "Phone calls and visits", "Written feedback with instant notifications"),
    ("Progress overview", "Spreadsheets at the end of term", "Live dashboards for every role"),
]

FOOTER_PLATFORM = [
    ("Features", "#features"),
    ("How it works", "#how-it-works"),
    ("Why DAMS", "#why-dams"),
]

# PLACEHOLDER contact details: replace with the attachment office's real details.
CONTACT = {
    "office": "Attachment Office, Main Campus",
    "email": "attachments@university.example",
    "phone": "+254 700 000 000",
    "hours": "Monday to Friday, 8:00 to 17:00",
}

# PLACEHOLDER social links: the profiles do not exist yet, so they are not real links.
SOCIAL = [
    ("bi-linkedin", "LinkedIn"),
    ("bi-twitter-x", "X (Twitter)"),
    ("bi-facebook", "Facebook"),
    ("bi-youtube", "YouTube"),
]
