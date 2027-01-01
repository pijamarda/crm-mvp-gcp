"""Django settings for School Extra-Activities CRM MVP."""

from __future__ import annotations

import os
from pathlib import Path

import dj_database_url
from cryptography.fernet import Fernet, MultiFernet
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv_if_present(dotenv_path: Path) -> None:
    """Load simple KEY=VALUE lines from local .env without overriding existing env vars."""
    if not dotenv_path.is_file():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv_if_present(BASE_DIR / ".env")


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_list(name: str, default: list[str] | None = None) -> list[str]:
    raw = os.environ.get(name, "")
    items = [item.strip() for item in raw.split(",") if item.strip()]
    return items if items else (default or [])


DEBUG = _env_bool("DEBUG", default=False)
AUTH_MODE = os.environ.get("AUTH_MODE", "dev" if DEBUG else "iap").strip().lower()

KNOWN_INSECURE_DEV_FERNET_KEYS = frozenset(
    {
        "v1b7r9S8Y0b5H6t9K2m4P6q8R0u2W4y6Z8a0C2e4G6I=",
    }
)


def validate_runtime_security_config(
    *,
    debug: bool,
    auth_mode: str,
    secret_key: str,
    encryption_keys_raw: str,
    iap_audience: str,
    allowed_workspace_domain: str,
    google_groups_rbac_enabled: bool = False,
    google_role_groups: dict[str, str] | None = None,
) -> MultiFernet:
    """Fail-closed validation for auth mode, secrets, Google Groups RBAC, and field encryption keys."""
    if auth_mode not in {"iap", "dev"}:
        raise ImproperlyConfigured(f"Unsupported AUTH_MODE '{auth_mode}'. Expected 'iap' or 'dev'.")

    if auth_mode == "dev" and not debug:
        raise ImproperlyConfigured(
            "AUTH_MODE=dev is strictly forbidden when DEBUG=False. "
            "Production deployments must use AUTH_MODE=iap."
        )

    if not secret_key:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set.")

    if not debug and secret_key.startswith("dev-only"):
        raise ImproperlyConfigured("Refusing to start in production with a dev-only DJANGO_SECRET_KEY.")

    if auth_mode == "iap" and not debug:
        if not iap_audience:
            raise ImproperlyConfigured("IAP_EXPECTED_AUDIENCE must be set when AUTH_MODE=iap in production.")
        if not allowed_workspace_domain:
            raise ImproperlyConfigured("ALLOWED_WORKSPACE_DOMAIN must be set when AUTH_MODE=iap in production.")
        if google_groups_rbac_enabled:
            configured_groups = {
                role: (email or "").strip().lower()
                for role, email in (google_role_groups or {}).items()
                if (email or "").strip()
            }
            if not configured_groups:
                raise ImproperlyConfigured(
                    "GOOGLE_GROUPS_RBAC_ENABLED=True requires at least one GOOGLE_GROUP_* "
                    "(Admin/Treasurer/Coordinator/Viewer) email to be configured."
                )

    raw_keys = [k.strip() for k in encryption_keys_raw.split(",") if k.strip()]
    if not raw_keys:
        raise ImproperlyConfigured(
            "FIELD_ENCRYPTION_KEYS (or FIELD_ENCRYPTION_KEY) must be configured with at least one valid Fernet key."
        )

    if not debug and any(k in KNOWN_INSECURE_DEV_FERNET_KEYS for k in raw_keys):
        raise ImproperlyConfigured(
            "Refusing to start in production with the sample development FIELD_ENCRYPTION_KEYS from .env.example."
        )

    fernets = []
    for key in raw_keys:
        try:
            fernets.append(Fernet(key.encode("utf-8")))
        except Exception as exc:
            raise ImproperlyConfigured("Invalid Fernet key in FIELD_ENCRYPTION_KEYS.") from exc
    return MultiFernet(fernets)


SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "dev-only-local-fallback-key" if DEBUG else "",
)
ALLOWED_WORKSPACE_DOMAIN = os.environ.get("ALLOWED_WORKSPACE_DOMAIN", "colegio-demo.es").strip().lower()
IAP_EXPECTED_AUDIENCE = os.environ.get("IAP_EXPECTED_AUDIENCE", "").strip()
IAP_CERTS_URL = os.environ.get(
    "IAP_CERTS_URL",
    "https://www.gstatic.com/iap/verify/public_key-jwk",
).strip()
IAP_ISSUER = "https://cloud.google.com/iap"
INITIAL_ADMIN_EMAILS = {e.lower() for e in _env_list("INITIAL_ADMIN_EMAILS", ["admin@colegio-demo.es"])}
BREAK_GLASS_ADMIN_EMAILS = {
    e.lower()
    for e in _env_list("BREAK_GLASS_ADMIN_EMAILS", sorted(INITIAL_ADMIN_EMAILS))
}

GOOGLE_ROLE_GROUPS = {
    "Admin": os.environ.get("GOOGLE_GROUP_ADMIN", "").strip().lower(),
    "Treasurer": os.environ.get("GOOGLE_GROUP_TREASURER", "").strip().lower(),
    "Coordinator": os.environ.get("GOOGLE_GROUP_COORDINATOR", "").strip().lower(),
    "Viewer": os.environ.get("GOOGLE_GROUP_VIEWER", "").strip().lower(),
}
_ANY_GOOGLE_GROUP_CONFIGURED = any(GOOGLE_ROLE_GROUPS.values())
GOOGLE_GROUPS_RBAC_ENABLED = _env_bool(
    "GOOGLE_GROUPS_RBAC_ENABLED",
    default=_ANY_GOOGLE_GROUP_CONFIGURED,
)
GOOGLE_GROUPS_CACHE_TTL_SECONDS = int(os.environ.get("GOOGLE_GROUPS_CACHE_TTL_SECONDS", "60"))

_RAW_ENCRYPTION_KEYS = os.environ.get("FIELD_ENCRYPTION_KEYS") or os.environ.get("FIELD_ENCRYPTION_KEY", "")
FIELD_ENCRYPTION_MULTI_FERNET = validate_runtime_security_config(
    debug=DEBUG,
    auth_mode=AUTH_MODE,
    secret_key=SECRET_KEY,
    encryption_keys_raw=_RAW_ENCRYPTION_KEYS,
    iap_audience=IAP_EXPECTED_AUDIENCE,
    allowed_workspace_domain=ALLOWED_WORKSPACE_DOMAIN,
    google_groups_rbac_enabled=GOOGLE_GROUPS_RBAC_ENABLED,
    google_role_groups=GOOGLE_ROLE_GROUPS,
)

ALLOWED_HOSTS = _env_list("ALLOWED_HOSTS", ["localhost", "127.0.0.1"] if DEBUG else [".run.app", "127.0.0.1", "localhost"])
CSRF_TRUSTED_ORIGINS = _env_list(
    "CSRF_TRUSTED_ORIGINS",
    ["http://localhost:8000", "http://127.0.0.1:8000"] if DEBUG else ["https://*.run.app"],
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts.apps.AccountsConfig",
    "audit.apps.AuditConfig",
    "crm.apps.CrmConfig",
    "billing.apps.BillingConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "config.security.RequestIDMiddleware",
    "config.security.ContentSecurityPolicyMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.WorkspaceIAPAuthMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "accounts.context_processors.auth_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Database configuration: PostgreSQL required in production; optional SQLite fallback in DEBUG=True
_DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
_DB_HOST = os.environ.get("DB_HOST", "").strip()

if _DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            _DATABASE_URL,
            conn_max_age=60,
            ssl_require=not DEBUG,
        )
    }
elif _DB_HOST:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("DB_NAME", "school_crm"),
            "USER": os.environ.get("DB_USER", "school_crm"),
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "HOST": _DB_HOST,
            "PORT": os.environ.get("DB_PORT", "5432"),
            "CONN_MAX_AGE": 60,
            "OPTIONS": {
                "sslmode": os.environ.get("DB_SSLMODE", "prefer" if DEBUG else "require"),
            },
        }
    }
elif DEBUG:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    raise ImproperlyConfigured(
        "PostgreSQL configuration (DATABASE_URL or DB_HOST) is required when DEBUG=False."
    )

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Europe/Madrid"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# HTTP & Cookie Security Hardening
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True

if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r"^healthz/?$"]
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "redact_iban": {
            "()": "config.security.IBANRedactingFilter",
        },
    },
    "formatters": {
        "standard": {
            "format": "[%(asctime)s] %(levelname)s %(name)s: %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["redact_iban"],
            "formatter": "standard",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": os.environ.get("LOG_LEVEL", "INFO"),
    },
}
