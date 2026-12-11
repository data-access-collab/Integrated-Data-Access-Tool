# ruff: noqa: ERA001, E501
"""Base settings to build other settings files upon."""

import os
from pathlib import Path

import environ
from django.contrib.messages import constants as message_constants

BASE_DIR = Path(__file__).resolve(strict=True).parent.parent.parent
# idat/
APPS_DIR = BASE_DIR / "idat"
env = environ.Env()

READ_DOT_ENV_FILE = env.bool("DJANGO_READ_DOT_ENV_FILE", default=False)
if READ_DOT_ENV_FILE:
    # OS environment variables take precedence over variables from .env
    env.read_env(str(BASE_DIR / ".env"))

# GENERAL
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#debug
DEBUG = env.bool("DJANGO_DEBUG", False)
# Local time zone. Choices are
# http://en.wikipedia.org/wiki/List_of_tz_zones_by_name
# though not all of them may be available with every OS.
# In Windows, this must be set to your system time zone.
TIME_ZONE = "UTC"
# https://docs.djangoproject.com/en/dev/ref/settings/#language-code
LANGUAGE_CODE = "en-us"
# https://docs.djangoproject.com/en/dev/ref/settings/#languages
# from django.utils.translation import gettext_lazy as _
# LANGUAGES = [
#     ('en', _('English')),
#     ('fr-fr', _('French')),
#     ('pt-br', _('Portuguese')),
# ]
# https://docs.djangoproject.com/en/dev/ref/settings/#site-id
SITE_ID = 1
# https://docs.djangoproject.com/en/dev/ref/settings/#use-i18n
USE_I18N = True
# https://docs.djangoproject.com/en/dev/ref/settings/#use-tz
USE_TZ = True
# https://docs.djangoproject.com/en/dev/ref/settings/#locale-paths
LOCALE_PATHS = [str(BASE_DIR / "locale")]

# DATABASES
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#databases

if os.getenv("DATABASE_URL", default=None):
    DATABASES = {"default": env.db("DATABASE_URL")}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env.str("POSTGRES_DB"),
            "USER": env.str("POSTGRES_USER"),
            "PASSWORD": env.str("POSTGRES_PASSWORD"),
            "HOST": env.str("POSTGRES_HOST", default="postgres"),
            "PORT": env.str("POSTGRES_PORT", default="5432"),
        },
    }

DATABASES["default"]["ATOMIC_REQUESTS"] = True
# https://docs.djangoproject.com/en/stable/ref/settings/#std:setting-DEFAULT_AUTO_FIELD

# URLS
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#root-urlconf
ROOT_URLCONF = "config.urls"
# https://docs.djangoproject.com/en/dev/ref/settings/#wsgi-application
WSGI_APPLICATION = "config.wsgi.application"

# APPS
# ------------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.sites",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # "django.contrib.humanize", # Handy template tags
    "django.contrib.admin",
    "django.contrib.postgres",  # ArrayField (dsa40_wizard.WizardInfo)
    "django.forms",
]
THIRD_PARTY_APPS = [
    "allauth",
    "allauth.account",
    "allauth.mfa",
    "corsheaders",
    "django_htmx",
    "django_cotton",
    "auditlog",
]

LOCAL_APPS = [
    "idat.users",
    "idat.dsa40_wizard",
    "idat.core",
    "idat.vlopse",
    "idat.dsa40_form_handler",
    "idat.dsa40_applications",
    "idat.legal",
]
# https://docs.djangoproject.com/en/dev/ref/settings/#installed-apps
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

# MIGRATIONS
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#migration-modules
MIGRATION_MODULES = {"sites": "idat.contrib.sites.migrations"}

# AUTHENTICATION
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#authentication-backends
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
# https://docs.djangoproject.com/en/dev/ref/settings/#auth-user-model
AUTH_USER_MODEL = "users.User"
# https://docs.djangoproject.com/en/dev/ref/settings/#login-redirect-url
LOGIN_REDIRECT_URL = "users:detail"
# https://docs.djangoproject.com/en/dev/ref/settings/#login-url
LOGIN_URL = "account_login"

# PASSWORDS
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#password-hashers
PASSWORD_HASHERS = [
    # https://docs.djangoproject.com/en/dev/topics/auth/passwords/#using-argon2-with-django
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
]
# Password reset links (allauth uses Django's token generator) expire after 1 hour
# https://docs.djangoproject.com/en/dev/ref/settings/#password-reset-timeout
PASSWORD_RESET_TIMEOUT = 60 * 60
# https://docs.djangoproject.com/en/dev/ref/settings/#auth-password-validators
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 15},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# MIDDLEWARE
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#middleware
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "idat.users.middleware.StaffSecurityMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "idat.core.middleware.HtmxMessagesMiddleware",
    "auditlog.middleware.AuditlogMiddleware",
]

# MESSAGES
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#message-tags
# level_tag = the UI tone (c-toast, partials/_messages.html): error → danger,
# debug → info; success, info and warning keep their names.
MESSAGE_TAGS = {
    message_constants.ERROR: "danger",
    message_constants.DEBUG: "info",
}

# STATIC
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#static-root
STATIC_ROOT = str(BASE_DIR / "staticfiles")
# https://docs.djangoproject.com/en/dev/ref/settings/#static-url
STATIC_URL = "/static/"
# https://docs.djangoproject.com/en/dev/ref/contrib/staticfiles/#std:setting-STATICFILES_DIRS
STATICFILES_DIRS = [str(APPS_DIR / "static")]
# https://docs.djangoproject.com/en/dev/ref/contrib/staticfiles/#staticfiles-finders
STATICFILES_FINDERS = [
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
]

# MEDIA
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#media-root
MEDIA_ROOT = str(APPS_DIR / "media")
# https://docs.djangoproject.com/en/dev/ref/settings/#media-url
MEDIA_URL = "/media/"

# TEMPLATES
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#templates
TEMPLATES = [
    {
        # https://docs.djangoproject.com/en/dev/ref/settings/#std:setting-TEMPLATES-BACKEND
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # https://docs.djangoproject.com/en/dev/ref/settings/#dirs
        "DIRS": [str(APPS_DIR / "templates")],
        # https://docs.djangoproject.com/en/dev/ref/settings/#app-dirs
        "APP_DIRS": True,
        "OPTIONS": {
            # https://docs.djangoproject.com/en/dev/ref/settings/#template-context-processors
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.template.context_processors.i18n",
                "django.template.context_processors.media",
                "django.template.context_processors.static",
                "django.template.context_processors.tz",
                "django.contrib.messages.context_processors.messages",
                "idat.users.context_processors.allauth_settings",
            ],
            "builtins": ["idat.core.templatetags.idat_base_tags"],
        },
    },
]

# https://docs.djangoproject.com/en/dev/ref/settings/#form-renderer
FORM_RENDERER = "idat.core.forms.renderers.IdatFormRenderer"

# FIXTURES
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#fixture-dirs
FIXTURE_DIRS = (str(APPS_DIR / "fixtures"),)

# SECURITY
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#session-cookie-httponly
SESSION_COOKIE_HTTPONLY = True
# https://docs.djangoproject.com/en/dev/ref/settings/#csrf-cookie-httponly
CSRF_COOKIE_HTTPONLY = True
# https://docs.djangoproject.com/en/dev/ref/settings/#x-frame-options
X_FRAME_OPTIONS = "DENY"

# EMAIL
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#email-backend
EMAIL_BACKEND = env(
    "DJANGO_EMAIL_BACKEND",
    default="django.core.mail.backends.smtp.EmailBackend",
)
# https://docs.djangoproject.com/en/dev/ref/settings/#email-timeout
EMAIL_TIMEOUT = 5

# ADMIN
# ------------------------------------------------------------------------------
# Django Admin URL.
ADMIN_URL = "admin/"
# https://docs.djangoproject.com/en/dev/ref/settings/#admins
ADMINS = ['"Luis Glaser" <l.glaser@comprensio.ai>']
# https://docs.djangoproject.com/en/dev/ref/settings/#managers
MANAGERS = ADMINS
# https://cookiecutter-django.readthedocs.io/en/latest/settings.html#other-environment-settings
# Force the `admin` sign in process to go through the `django-allauth` workflow
DJANGO_ADMIN_FORCE_ALLAUTH = env.bool("DJANGO_ADMIN_FORCE_ALLAUTH", default=True)

# LOGGING
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#logging
# See https://docs.djangoproject.com/en/dev/topics/logging for
# more details on how to customize your logging configuration.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "%(levelname)s %(asctime)s %(module)s %(process)d %(thread)d %(message)s",
        },
    },
    "handlers": {
        "console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "root": {"level": "INFO", "handlers": ["console"]},
}

REDIS_URL = env("REDIS_URL", default="redis://redis:6379/0")
REDIS_SSL = REDIS_URL.startswith("rediss://")


# django-allauth
# ------------------------------------------------------------------------------
ACCOUNT_ALLOW_REGISTRATION = env.bool("DJANGO_ACCOUNT_ALLOW_REGISTRATION", True)
# https://docs.allauth.org/en/latest/account/configuration.html
ACCOUNT_LOGIN_METHODS = {"email"}
# https://docs.allauth.org/en/latest/account/configuration.html
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*"]
# https://docs.allauth.org/en/latest/account/advanced.html#custom-user-models
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
# https://docs.allauth.org/en/latest/account/configuration.html
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
# https://docs.allauth.org/en/latest/account/configuration.html
ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS = 1
# One address per account: /accounts/email/ changes it (the new address replaces the
# old one once verified) instead of managing several.
# https://docs.allauth.org/en/latest/account/configuration.html
ACCOUNT_CHANGE_EMAIL = True
# Tell the old address when the e-mail or password changes (alarm on takeover)
ACCOUNT_EMAIL_NOTIFICATIONS = True
# Plain subjects ("Reset your password"); allauth's default prepends "[<site name>] "
ACCOUNT_EMAIL_SUBJECT_PREFIX = ""
# After confirming a changed address while signed in, back to the e-mail page
ACCOUNT_EMAIL_CONFIRMATION_AUTHENTICATED_REDIRECT_URL = "account_email"
# Requesting (or cancelling) an e-mail change asks for the password or a 2FA code
# ("Confirm it's you", unless signed in within ACCOUNT_REAUTHENTICATION_TIMEOUT).
ACCOUNT_REAUTHENTICATION_REQUIRED = True
# https://docs.allauth.org/en/latest/account/configuration.html
ACCOUNT_ADAPTER = "idat.users.adapters.AccountAdapter"
# https://docs.allauth.org/en/latest/account/forms.html
ACCOUNT_FORMS = {
    "login": "idat.users.forms.UserLoginForm",
    "signup": "idat.users.forms.UserSignupForm",
    "reauthenticate": "idat.users.forms.UserReauthenticateForm",
    "add_email": "idat.users.forms.UserAddEmailForm",
    "reset_password": "idat.users.forms.UserResetPasswordForm",
    "reset_password_from_key": "idat.users.forms.UserResetPasswordKeyForm",
    "change_password": "idat.users.forms.UserChangePasswordForm",
}


# MFA
MFA_SUPPORTED_TYPES = ["totp", "webauthn", "recovery_codes"]
MFA_PASSKEY_LOGIN_ENABLED = True
# Lifts two allauth.mfa guards:
# - no new e-mail address on a 2FA account while verification is by link (a link
#   proves only control of the mailbox): here the change link must be opened signed
#   in to the same account with a recent password or 2FA confirmation
#   (idat.users.views.ConfirmEmailChangeView).
# - no 2FA while an address is unverified (an attacker could sign up with someone
#   else's address and lock its owner out): ACCOUNT_EMAIL_VERIFICATION = "mandatory"
#   keeps unverified accounts from signing in at all. Keep it mandatory; a test
#   checks this.
MFA_ALLOW_UNVERIFIED_EMAIL = True
# https://docs.allauth.org/en/latest/mfa/forms.html
MFA_FORMS = {
    "authenticate": "idat.users.forms.UserMFAAuthenticateForm",
    "reauthenticate": "idat.users.forms.UserMFAReauthenticateForm",
}

# Staff are logged out after this many seconds without a request
# (see idat.users.middleware.StaffSecurityMiddleware)
STAFF_SESSION_IDLE_TIMEOUT = 60 * 60 * 8

# AUDITLOG
# ------------------------------------------------------------------------------
# https://django-auditlog.readthedocs.io/en/latest/usage.html#settings
# Only the models listed here are logged; a new model is not audited until it is
# added. Sessions, content types, permissions and sites are left out on purpose.
AUDITLOG_INCLUDE_TRACKING_MODELS = (
    # Accounts: privilege changes (is_staff, is_superuser, groups) and password changes
    {
        "model": "users.User",
        "exclude_fields": ["last_login"],  # changes on every sign-in
        "mask_fields": ["password"],
        "mask_callable": "idat.core.audit.redact",
        "m2m_fields": ["groups", "user_permissions"],
    },
    "account.EmailAddress",
    # 2FA added or removed; data holds the TOTP secret and recovery-code seed
    {"model": "mfa.Authenticator", "exclude_fields": ["data", "last_used_at"]},
    # Content managed in the admin
    "vlopse.Vlopse",
    "dsa40_form_handler.DSAQuestion",
    "dsa40_form_handler.VLOPSEQuestion",
    "dsa40_wizard.WizardInfo",
    # Research projects and their cases
    "dsa40_applications.ResearchProject",
    "dsa40_applications.AccessCase",
    "dsa40_applications.AccessApplication",
    "dsa40_applications.CaseEvent",
    "dsa40_applications.Communication",
    # The children of Answer; their entries include the inherited _value
    "dsa40_applications.DSAAnswer",
    "dsa40_applications.VLOPSEAnswer",
    # data is the file itself
    {"model": "dsa40_applications.VersionedUploadedFile", "exclude_fields": ["data"]},
    # legal
    "legal.LegalDocument",
    "legal.LegalDocumentVersion",
    "legal.TermsAcceptance",
)
# Models of the idat apps that are deliberately not audited. Every other idat model
# must be in AUDITLOG_INCLUDE_TRACKING_MODELS (system check idat.core.checks).
AUDITLOG_UNTRACKED_MODELS = (
    # Parent table of DSAAnswer and VLOPSEAnswer, which are audited
    "dsa40_applications.Answer",
)
# Changes as typed JSON (numbers, booleans, null) rather than strings
AUDITLOG_STORE_JSON_CHANGES = True
# Fixtures (loaddata) are not user actions
AUDITLOG_DISABLE_ON_RAW_SAVE = True
# No IP addresses in the log: entries keep actor, time and correlation id (cid).
AUDITLOG_DISABLE_REMOTE_ADDR = True
