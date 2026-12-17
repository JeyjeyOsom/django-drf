"""Settings for the referral prototype.

Uses Postgres when POSTGRES_DB is set (row locks only really work there),
otherwise falls back to SQLite so `manage.py runserver` works with no setup.

Django reads this file when it starts. Every setting is a plain Python
variable written in CAPITALS.
"""

import os
from pathlib import Path

# The project's root folder (the one containing manage.py). Other paths are built from it.
BASE_DIR = Path(__file__).resolve().parent.parent

# os.environ.get("NAME", default) reads an environment variable, or uses the default if it isn't set.
# Reading secrets from the environment keeps them out of the code.

# Django uses SECRET_KEY to sign things like session cookies. A real server must set its own secret value.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-not-a-secret")
# DEBUG shows detailed error pages. Useful on your own machine; it must be off ("0") on a real server.
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
# The host names this site may be served under. Django rejects requests for any other host.
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

# The "apps" this project uses. Django's own apps come first, then third-party ones, then ours.
INSTALLED_APPS = [
    "django.contrib.admin",  # the /admin/ site
    "django.contrib.auth",  # users, passwords and permissions
    "django.contrib.contenttypes",  # needed by auth and admin
    "django.contrib.sessions",  # remembers who is logged in between requests
    "django.contrib.messages",  # one-off messages like "Saved", used by the admin
    "django.contrib.staticfiles",  # serves CSS and JavaScript files
    "rest_framework",  # Django REST Framework, which we use to build the API
    "referrals",  # our app
]

# Middleware is code that runs on every request before it reaches a view, and on every response after.
# Order matters: each one wraps the ones below it. These are Django's standard defaults.
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",  # protects forms against cross-site request forgery
    "django.contrib.auth.middleware.AuthenticationMiddleware",  # sets request.user
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",  # stops other sites showing ours in a frame
]

# The file that holds the top-level list of URLs.
ROOT_URLCONF = "config.urls"

# How Django builds HTML pages. We have none of our own; the admin and DRF's browsable API use this.
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        # Look for templates inside each installed app.
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# The entry point a production web server uses to run the app (see wsgi.py).
WSGI_APPLICATION = "config.wsgi.application"

# Which database to use. If POSTGRES_DB is set, connect to Postgres; otherwise use a local SQLite file.
if os.environ.get("POSTGRES_DB"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ["POSTGRES_DB"],
            "USER": os.environ.get("POSTGRES_USER", "postgres"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
            "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            # SQLite keeps the whole database in one file, db.sqlite3, with nothing to install.
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# Rules a new password must pass, such as a minimum length and not being a common password.
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
# Minnesota's time zone, used when showing dates.
TIME_ZONE = "America/Chicago"
USE_I18N = True
# Store all dates and times in UTC in the database, and convert them for display.
USE_TZ = True

# The URL prefix for CSS and JavaScript files.
STATIC_URL = "static/"
# The type of the automatic "id" column Django adds to every table. BigAutoField is a 64-bit number.
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Settings for Django REST Framework.
REST_FRAMEWORK = {
    # How the API works out who is making a request:
    # SessionAuthentication: a logged-in browser session (used by the browsable API pages).
    # BasicAuthentication: a username and password sent with each request (used in the README's curl examples).
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
        "rest_framework.authentication.BasicAuthentication",
    ],
    # Every endpoint requires a logged-in user unless a view says otherwise.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
}
