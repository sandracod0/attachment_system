"""
Django settings for the Digital Attachment Management System.

All secrets and environment-specific values are read from environment
variables (normally a `.env` file in the project root - see `.env.example`).
Nothing secret is hard-coded here, so this file is safe to commit to GitHub.
"""

from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Environment variables
# ---------------------------------------------------------------------------
# environ.Env lets us declare the expected type and a safe default for each
# variable. Defaults are chosen so that a missing setting fails *safe*
# (e.g. DEBUG defaults to False).
env = environ.Env(
    DEBUG=(bool, False),
    DB_ENGINE=(str, "sqlite"),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    SECURE_SSL=(bool, False),
    SESSION_IDLE_TIMEOUT_MINUTES=(int, 30),
)
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY", default="")
DEBUG = env("DEBUG")
if not SECRET_KEY:
    if DEBUG:
        # Only acceptable for local development; production must set a key.
        SECRET_KEY = "dev-only-insecure-key-change-me"
    else:
        raise environ.ImproperlyConfigured("SECRET_KEY must be set when DEBUG is False.")

ALLOWED_HOSTS = env("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "django.contrib.sitemaps",  # /sitemap.xml
    # Third-party
    "axes",  # login throttling (see AXES_* settings below)
    # Project apps
    "core",
    "accounts",
    "organisations",
    "applications",
    "placements",
    "documents",
    "notifications",
    "logbooks",
    "assessments",
    "reports",
    "landing",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Content-Security-Policy and Permissions-Policy headers on every response.
    "core.middleware.SecurityHeadersMiddleware",
    # Sends users with a temporary password to the change-password page.
    "core.middleware.ForcePasswordChangeMiddleware",
    # django-axes recommends being last so it sees the final response.
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.site",
                "notifications.context_processors.unread_notifications",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
# DB_ENGINE=mysql  -> MySQL (the project's main database)
# DB_ENGINE=sqlite -> a local file, handy for quick development and testing
if env("DB_ENGINE") == "mysql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": env("DB_NAME", default="attachment_db"),
            "USER": env("DB_USER", default="attachment_user"),
            "PASSWORD": env("DB_PASSWORD", default=""),
            "HOST": env("DB_HOST", default="127.0.0.1"),
            "PORT": env("DB_PORT", default="3306"),
            "OPTIONS": {
                # utf8mb4 stores every Unicode character (including emoji);
                # strict mode makes MySQL reject invalid data instead of
                # silently truncating it.
                "charset": "utf8mb4",
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"

AUTHENTICATION_BACKENDS = [
    # AxesStandaloneBackend must come first so locked-out users are refused
    # before their password is even checked.
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:dashboard"
LOGOUT_REDIRECT_URL = "accounts:login"

# Django's default hasher (PBKDF2 with SHA256) is used - we do not override
# PASSWORD_HASHERS. The validators below stop weak passwords.
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Failed-login throttling (django-axes) ---------------------------------
# Why django-axes instead of a home-made throttle: it is a mature, widely
# used and tested package. Writing our own lockout logic would add security-
# sensitive code that we would have to test and defend ourselves.
# Rule: 5 failed attempts for the same username from the same IP address
# locks that combination for 15 minutes. A successful login resets the count.
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = "accounts/locked_out.html"

# ---------------------------------------------------------------------------
# Sessions - log users out after a period of inactivity
# ---------------------------------------------------------------------------
# SESSION_SAVE_EVERY_REQUEST renews the expiry on every request, so the
# timeout counts from the user's *last* activity, not from login.
SESSION_COOKIE_AGE = env("SESSION_IDLE_TIMEOUT_MINUTES") * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True  # JavaScript cannot read the session cookie
CSRF_COOKIE_HTTPONLY = True     # we never read the CSRF cookie from JS

# ---------------------------------------------------------------------------
# Production security (switched on with SECURE_SSL=True behind HTTPS)
# ---------------------------------------------------------------------------
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
if env("SECURE_SSL"):
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True  # cookies only sent over HTTPS
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=3600)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# ---------------------------------------------------------------------------
# Internationalisation
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Africa/Nairobi"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static and uploaded (media) files
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"  # used by `collectstatic` in production

# Uploaded files live in MEDIA_ROOT, which is separate from static files.
# There is deliberately NO public URL for media: every download goes through
# a view that checks permissions first (added in Increment 2).
MEDIA_ROOT = BASE_DIR / env("MEDIA_DIR", default="media")
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024

# ---------------------------------------------------------------------------
# Email - prints to the console unless an SMTP server is configured
# ---------------------------------------------------------------------------
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
# Give up after 15 seconds if the mail server does not answer, so a wrong
# setting can never freeze a page (the account is still created).
EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=15)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="DAMS <no-reply@example.com>")

# ---------------------------------------------------------------------------
# Messages - map Django message levels to Bootstrap alert classes
# ---------------------------------------------------------------------------
from django.contrib.messages import constants as message_constants  # noqa: E402

MESSAGE_TAGS = {message_constants.ERROR: "danger"}

SITE_NAME = "DAMS"
SITE_FULL_NAME = "Digital Attachment Management System"

# Full address of the site, used to build links inside emails
# (e.g. the "set your password" link). Change it in .env for production.
SITE_URL = env("SITE_URL", default="http://127.0.0.1:8000").rstrip("/")

# Published in /.well-known/security.txt for people reporting security problems.
SECURITY_CONTACT_EMAIL = env("SECURITY_CONTACT_EMAIL", default="attachments@university.example")

# How long "set/reset your password" links stay valid. Links also stop
# working as soon as they are used, because the token includes the
# current password hash.
PASSWORD_LINK_HOURS = env.int("PASSWORD_LINK_HOURS", default=24)
PASSWORD_RESET_TIMEOUT = PASSWORD_LINK_HOURS * 60 * 60

# At most this many reset emails per IP address per hour (stops email flooding).
PASSWORD_RESET_LIMIT_PER_HOUR = 5

# ---------------------------------------------------------------------------
# Logging - errors go to the console (and the server log), never to users
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}
