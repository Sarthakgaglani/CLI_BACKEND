import os
from typing import List
from backend_cli.generators import BaseGenerator
from backend_cli.utils.file_writer import write_file, make_dir, write_empty_init
from backend_cli.utils.naming import to_pascal_case, to_title
from backend_cli.exceptions import GeneratorError


class DRFGenerator(BaseGenerator):
    def __init__(self, project_name: str, apps: List[str]):
        super().__init__(project_name, apps)
        self.root = project_name

    def generate(self) -> None:
        try:
            self._create_root_files()
            self._create_project_package()
            self._create_apps()
            self._create_common()
            self._create_scripts()
        except OSError as e:
            raise GeneratorError(f"File system error: {e}") from e

    # ------------------------------------------------------------------
    # Root-level files
    # ------------------------------------------------------------------

    def _create_root_files(self) -> None:
        p = self.project_name
        r = self.root

        write_file(f"{r}/manage.py", self._manage_py())
        write_file(f"{r}/requirements.txt", self._requirements_txt())
        write_file(f"{r}/Dockerfile", self._dockerfile())
        write_file(f"{r}/docker-compose.yml", self._docker_compose())
        write_file(f"{r}/.env.example", self._env_example())
        write_file(f"{r}/.gitignore", self._gitignore())
        write_file(f"{r}/Makefile", self._makefile())
        write_file(f"{r}/pyproject.toml", self._pyproject_toml())
        write_file(f"{r}/README.md", self._readme())

    def _manage_py(self) -> str:
        p = self.project_name
        return f"""#!/usr/bin/env python
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "{p}.settings.dev")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
"""

    def _requirements_txt(self) -> str:
        return """Django>=4.2,<5.0
djangorestframework>=3.14
django-environ>=0.11
psycopg2-binary>=2.9
celery[redis]>=5.3
redis>=5.0
django-redis>=5.4
drf-spectacular>=0.27
django-filter>=23.0
djangorestframework-simplejwt>=5.3
gunicorn>=21.0
Pillow>=10.0
django-cors-headers>=4.3
whitenoise>=6.6
django-extensions>=3.2.3
django-celery-beat>=2.5.0
pytest>=7.4
pytest-django>=4.7
pytest-cov>=4.1
factory-boy>=3.3
black>=23.0
isort>=5.12
flake8>=6.0
mypy>=1.5
django-stubs>=4.2
"""

    def _dockerfile(self) -> str:
        return """FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \\
    build-essential libpq-dev curl && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN chmod +x scripts/entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["scripts/entrypoint.sh"]
"""

    def _docker_compose(self) -> str:
        p = self.project_name
        return f"""version: "3.9"

services:
  backend:
    build: .
    volumes:
      - .:/app
    env_file:
      - .env
    ports:
      - "8000:8000"
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/health/"]
      interval: 5s
      timeout: 5s
      retries: 10
      start_period: 30s

  postgres:
    image: postgres:15-alpine
    environment:
      POSTGRES_DB: ${{DB_NAME:-{p}_db}}
      POSTGRES_USER: ${{DB_USER:-postgres}}
      POSTGRES_PASSWORD: ${{DB_PASSWORD:-postgres}}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 5s
      retries: 5

  celery_worker:
    build: .
    command: celery -A {p} worker -l info
    volumes:
      - .:/app
    env_file:
      - .env
    depends_on:
      backend:
        condition: service_healthy
      redis:
        condition: service_healthy

  celery_beat:
    build: .
    command: celery -A {p} beat -l info --scheduler django_celery_beat.schedulers:DatabaseScheduler
    volumes:
      - .:/app
    env_file:
      - .env
    depends_on:
      backend:
        condition: service_healthy
      redis:
        condition: service_healthy

volumes:
  postgres_data:
"""

    def _env_example(self) -> str:
        p = self.project_name
        return f"""DJANGO_SETTINGS_MODULE={p}.settings.dev
SECRET_KEY=change-me-in-production-use-long-random-string
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1

DB_NAME={p}_db
DB_USER=postgres
DB_PASSWORD=postgres
DB_HOST=postgres
DB_PORT=5432

REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/1
CELERY_RESULT_BACKEND=redis://redis:6379/2

CORS_ALLOWED_ORIGINS=http://localhost:3000
"""

    def _gitignore(self) -> str:
        return """__pycache__/
*.py[cod]
*$py.class
*.egg-info/
dist/
build/
.eggs/
.env
.venv/
venv/
env/
*.sqlite3
*.log
.DS_Store
media/
staticfiles/
.pytest_cache/
.coverage
htmlcov/
.mypy_cache/
*.mo
*.pot
node_modules/
"""

    def _makefile(self) -> str:
        return """.PHONY: run migrate makemigrations createsuperuser shell test lint format docker-up docker-down

run:
\tpython manage.py runserver 0.0.0.0:8000

migrate:
\tpython manage.py migrate

makemigrations:
\tpython manage.py makemigrations

createsuperuser:
\tpython manage.py createsuperuser

shell:
\tpython manage.py shell

test:
\tpython -m pytest

test-cov:
\tpython -m pytest --cov=. --cov-report=html

lint:
\tflake8 . && mypy .

format:
\tblack . && isort .

docker-up:
\tdocker compose up --build

docker-down:
\tdocker compose down -v

collectstatic:
\tpython manage.py collectstatic --noinput
"""

    def _pyproject_toml(self) -> str:
        p = self.project_name
        return f"""[tool.pytest.ini_options]
DJANGO_SETTINGS_MODULE = "{p}.settings.test"
python_files = ["test_*.py"]
python_classes = ["Test*"]
python_functions = ["test_*"]
addopts = "-v --tb=short"

[tool.black]
line-length = 88
target-version = ["py311"]

[tool.isort]
profile = "black"
known_django = ["django"]
known_drf = ["rest_framework"]
sections = ["FUTURE", "STDLIB", "DJANGO", "DRF", "THIRDPARTY", "FIRSTPARTY", "LOCALFOLDER"]

[tool.mypy]
python_version = "3.11"
ignore_missing_imports = true
plugins = ["mypy_django_plugin.main"]

[tool.django-stubs]
django_settings_module = "{p}.settings.test"
"""

    def _readme(self) -> str:
        p = self.project_name
        title = to_title(p)
        apps_list = "\n".join(f"- `{a}`" for a in self.apps)
        return f"""# {title}

A production-ready Django REST Framework project.

## Apps

{apps_list}

## Quick Start

```bash
cp .env.example .env
docker compose up --build
```

The API will be available at http://localhost:8000/api/

API documentation: http://localhost:8000/api/docs/

## Development

```bash
python -m venv .venv
source .venv/bin/activate  # or .venv\\Scripts\\activate on Windows
pip install -r requirements.txt
cp .env.example .env
# Edit .env to use local DB settings
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

## Testing

```bash
make test
make test-cov
```

## Code Quality

```bash
make lint
make format
```
"""

    # ------------------------------------------------------------------
    # Project package (settings, urls, wsgi, asgi, celery)
    # ------------------------------------------------------------------

    def _create_project_package(self) -> None:
        p = self.project_name
        pkg = f"{self.root}/{p}"
        write_empty_init(pkg)
        write_file(f"{pkg}/wsgi.py", self._wsgi())
        write_file(f"{pkg}/asgi.py", self._asgi())
        write_file(f"{pkg}/urls.py", self._urls())
        write_file(f"{pkg}/celery.py", self._celery())
        # settings
        settings_dir = f"{pkg}/settings"
        write_empty_init(settings_dir)
        write_file(f"{settings_dir}/base.py", self._settings_base())
        write_file(f"{settings_dir}/dev.py", self._settings_dev())
        write_file(f"{settings_dir}/prod.py", self._settings_prod())
        write_file(f"{settings_dir}/test.py", self._settings_test())

    def _wsgi(self) -> str:
        p = self.project_name
        return f"""import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "{p}.settings.dev")

application = get_wsgi_application()
"""

    def _asgi(self) -> str:
        p = self.project_name
        return f"""import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "{p}.settings.dev")

application = get_asgi_application()
"""

    def _urls(self) -> str:
        p = self.project_name
        app_url_includes = "\n".join(
            f'    path("api/{a}/", include("apps.{a}.urls")),'
            for a in self.apps
        )
        return f"""from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
    SpectacularRedocView,
)
from common.health import health_check

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health_check, name="health-check"),
    # App URLs
{app_url_includes}
    # API Schema & Docs
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
"""

    def _celery(self) -> str:
        p = self.project_name
        return f"""import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "{p}.settings.dev")

app = Celery("{p}")

app.config_from_object("django.conf:settings", namespace="CELERY")

app.autodiscover_tasks()


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f"Request: {{self.request!r}}")
"""

    def _settings_base(self) -> str:
        p = self.project_name
        local_apps = "\n".join(f'    "apps.{a}",' for a in self.apps)
        return f"""import os
from pathlib import Path
import environ

env = environ.Env()
BASE_DIR = Path(__file__).resolve().parent.parent.parent

environ.Env.read_env(os.path.join(BASE_DIR, ".env"))

SECRET_KEY = env("SECRET_KEY", default="unsafe-secret-key-change-in-production")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework_simplejwt",
    "drf_spectacular",
    "django_filters",
    "corsheaders",
    "django_celery_beat",
]

LOCAL_APPS = [
{local_apps}
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "common.middleware.RequestLoggingMiddleware",
]

ROOT_URLCONF = "{p}.urls"
WSGI_APPLICATION = "{p}.wsgi.application"
ASGI_APPLICATION = "{p}.asgi.application"

TEMPLATES = [
    {{
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {{
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        }},
    }},
]

DATABASES = {{
    "default": {{
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME", default="{p}_db"),
        "USER": env("DB_USER", default="postgres"),
        "PASSWORD": env("DB_PASSWORD", default="postgres"),
        "HOST": env("DB_HOST", default="localhost"),
        "PORT": env("DB_PORT", default="5432"),
    }}
}}

CACHES = {{
    "default": {{
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": env("REDIS_URL", default="redis://localhost:6379/0"),
        "OPTIONS": {{
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
        }},
    }}
}}

AUTH_PASSWORD_VALIDATORS = [
    {{"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"}},
    {{"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"}},
    {{"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"}},
    {{"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"}},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {{
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
        "rest_framework.parsers.FormParser",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "common.pagination.StandardResultsPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "common.exceptions.custom_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}}

SPECTACULAR_SETTINGS = {{
    "TITLE": "{to_title(p)} API",
    "DESCRIPTION": "Production-ready API built with Django REST Framework.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
}}

from datetime import timedelta

SIMPLE_JWT = {{
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=60),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}}

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://localhost:6379/2")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"

CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS",
    default=["http://localhost:3000"],
)

LOGGING = {{
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {{
        "verbose": {{
            "format": "{{levelname}} {{asctime}} {{module}} {{process:d}} {{thread:d}} {{message}}",
            "style": "{{",
        }},
        "simple": {{
            "format": "{{levelname}} {{message}}",
            "style": "{{",
        }},
    }},
    "handlers": {{
        "console": {{
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        }},
    }},
    "root": {{
        "handlers": ["console"],
        "level": "INFO",
    }},
    "loggers": {{
        "django": {{
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        }},
        "django.request": {{
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        }},
    }},
}}
"""

    def _settings_dev(self) -> str:
        p = self.project_name
        return f"""from {p}.settings.base import *  # noqa: F401, F403

DEBUG = True

INSTALLED_APPS += ["django_extensions"]  # noqa: F405

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

INTERNAL_IPS = ["127.0.0.1", "localhost"]

# Disable password complexity in development
AUTH_PASSWORD_VALIDATORS = []
"""

    def _settings_prod(self) -> str:
        p = self.project_name
        return f"""from {p}.settings.base import *  # noqa: F401, F403
import environ

env = environ.Env()

DEBUG = False

SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
X_FRAME_OPTIONS = "DENY"

# Use a proper email backend in production
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = env("EMAIL_HOST", default="smtp.sendgrid.net")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_USE_TLS = True
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="noreply@{p}.com")
"""

    def _settings_test(self) -> str:
        p = self.project_name
        return f"""from {p}.settings.base import *  # noqa: F401, F403

DEBUG = True

DATABASES = {{
    "default": {{
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }}
}}

CACHES = {{
    "default": {{
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    }}
}}

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

AUTH_PASSWORD_VALIDATORS = []
"""

    # ------------------------------------------------------------------
    # Apps
    # ------------------------------------------------------------------

    def _create_apps(self) -> None:
        for app in self.apps:
            self._create_app(app)

    def _create_app(self, app: str) -> None:
        r = self.root
        app_dir = f"{r}/apps/{app}"
        pascal = to_pascal_case(app)

        write_empty_init(app_dir)
        write_file(f"{app_dir}/admin.py", self._app_admin(app, pascal))
        write_file(f"{app_dir}/apps.py", self._app_apps(app, pascal))
        write_file(f"{app_dir}/urls.py", self._app_urls(app, pascal))

        # models/
        models_dir = f"{app_dir}/models"
        write_empty_init(models_dir)
        write_file(f"{models_dir}/{app}.py", self._app_model(app, pascal))
        # update models __init__ to export
        write_file(f"{models_dir}/__init__.py", f"from apps.{app}.models.{app} import {pascal}  # noqa: F401\n")

        # serializers/
        ser_dir = f"{app_dir}/serializers"
        write_empty_init(ser_dir)
        write_file(f"{ser_dir}/{app}_serializer.py", self._app_serializer(app, pascal))
        write_file(f"{ser_dir}/__init__.py", f"from apps.{app}.serializers.{app}_serializer import {pascal}Serializer, {pascal}CreateSerializer, {pascal}UpdateSerializer  # noqa: F401\n")

        # views/
        views_dir = f"{app_dir}/views"
        write_empty_init(views_dir)
        write_file(f"{views_dir}/{app}_view.py", self._app_view(app, pascal))
        write_file(f"{views_dir}/__init__.py", f"from apps.{app}.views.{app}_view import {pascal}ViewSet  # noqa: F401\n")

        # services/
        svc_dir = f"{app_dir}/services"
        write_empty_init(svc_dir)
        write_file(f"{svc_dir}/{app}_service.py", self._app_service(app, pascal))
        write_file(f"{svc_dir}/__init__.py", f"from apps.{app}.services.{app}_service import {pascal}Service  # noqa: F401\n")

        # selectors/
        sel_dir = f"{app_dir}/selectors"
        write_empty_init(sel_dir)
        write_file(f"{sel_dir}/{app}_selector.py", self._app_selector(app, pascal))
        write_file(f"{sel_dir}/__init__.py", f"from apps.{app}.selectors.{app}_selector import {pascal}Selector  # noqa: F401\n")

        # permissions/
        perm_dir = f"{app_dir}/permissions"
        write_empty_init(perm_dir)
        write_file(f"{perm_dir}/{app}_permission.py", self._app_permission(app, pascal))
        write_file(f"{perm_dir}/__init__.py", f"from apps.{app}.permissions.{app}_permission import Is{pascal}Owner, Is{pascal}AdminOrReadOnly  # noqa: F401\n")

        # filters/
        filt_dir = f"{app_dir}/filters"
        write_empty_init(filt_dir)
        write_file(f"{filt_dir}/{app}_filter.py", self._app_filter(app, pascal))
        write_file(f"{filt_dir}/__init__.py", f"from apps.{app}.filters.{app}_filter import {pascal}Filter  # noqa: F401\n")

        # tasks/
        tasks_dir = f"{app_dir}/tasks"
        write_empty_init(tasks_dir)
        write_file(f"{tasks_dir}/{app}_tasks.py", self._app_tasks(app, pascal))
        write_file(f"{tasks_dir}/__init__.py", f"from apps.{app}.tasks.{app}_tasks import log_{app}_created  # noqa: F401\n")

        # migrations/
        mig_dir = f"{app_dir}/migrations"
        write_empty_init(mig_dir)

        # tests/
        tests_dir = f"{app_dir}/tests"
        write_empty_init(tests_dir)
        write_file(f"{tests_dir}/test_models.py", self._test_models(app, pascal))
        write_file(f"{tests_dir}/test_views.py", self._test_views(app, pascal))
        write_file(f"{tests_dir}/test_services.py", self._test_services(app, pascal))

    def _app_admin(self, app: str, pascal: str) -> str:
        return f"""from django.contrib import admin
from apps.{app}.models import {pascal}


@admin.register({pascal})
class {pascal}Admin(admin.ModelAdmin):
    list_display = ("id", "name", "is_active", "created_at", "updated_at")
    list_filter = ("is_active", "created_at")
    search_fields = ("name", "description")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25
"""

    def _app_apps(self, app: str, pascal: str) -> str:
        return f"""from django.apps import AppConfig


class {pascal}Config(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.{app}"
    verbose_name = "{to_title(app)}"

    def ready(self):
        pass  # Import signals here if needed
"""

    def _app_urls(self, app: str, pascal: str) -> str:
        return f"""from django.urls import path, include
from rest_framework.routers import DefaultRouter
from apps.{app}.views import {pascal}ViewSet

router = DefaultRouter()
router.register(r"{app}s", {pascal}ViewSet, basename="{app}")

urlpatterns = [
    path("", include(router.urls)),
]
"""

    def _app_model(self, app: str, pascal: str) -> str:
        return f"""from django.db import models


class {pascal}(models.Model):
    name = models.CharField(max_length=255, db_index=True)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "{app}"
        verbose_name = "{to_title(app)}"
        verbose_name_plural = "{to_title(app)}s"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.name

    def deactivate(self) -> None:
        self.is_active = False
        self.save(update_fields=["is_active", "updated_at"])

    def activate(self) -> None:
        self.is_active = True
        self.save(update_fields=["is_active", "updated_at"])
"""

    def _app_serializer(self, app: str, pascal: str) -> str:
        return f"""from rest_framework import serializers
from apps.{app}.models import {pascal}


class {pascal}Serializer(serializers.ModelSerializer):
    class Meta:
        model = {pascal}
        fields = ["id", "name", "description", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class {pascal}CreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = {pascal}
        fields = ["name", "description"]

    def validate_name(self, value: str) -> str:
        if len(value.strip()) < 2:
            raise serializers.ValidationError("Name must be at least 2 characters.")
        return value.strip()


class {pascal}UpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = {pascal}
        fields = ["name", "description", "is_active"]

    def validate_name(self, value: str) -> str:
        if len(value.strip()) < 2:
            raise serializers.ValidationError("Name must be at least 2 characters.")
        return value.strip()
"""

    def _app_view(self, app: str, pascal: str) -> str:
        return f"""from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiParameter

from apps.{app}.models import {pascal}
from apps.{app}.serializers import {pascal}Serializer, {pascal}CreateSerializer, {pascal}UpdateSerializer
from apps.{app}.services import {pascal}Service
from apps.{app}.selectors import {pascal}Selector
from apps.{app}.filters import {pascal}Filter
from common.pagination import StandardResultsPagination
from common.responses import success_response, error_response


@extend_schema(tags=["{to_title(app)}"])
class {pascal}ViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    pagination_class = StandardResultsPagination
    filterset_class = {pascal}Filter
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at", "updated_at"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return {pascal}Selector.list_active()

    def get_serializer_class(self):
        if self.action == "create":
            return {pascal}CreateSerializer
        if self.action in ["update", "partial_update"]:
            return {pascal}UpdateSerializer
        return {pascal}Serializer

    @extend_schema(
        summary="List {to_title(app)}s",
        description="Returns a paginated list of all active {app}s.",
    )
    def list(self, request: Request, *args, **kwargs) -> Response:
        return super().list(request, *args, **kwargs)

    @extend_schema(
        summary="Create {to_title(app)}",
        description="Creates a new {app}.",
    )
    def create(self, request: Request, *args, **kwargs) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        instance = {pascal}Service.create(**serializer.validated_data)
        return Response(
            {pascal}Serializer(instance).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        summary="Retrieve {to_title(app)}",
        description="Returns a single {app} by ID.",
    )
    def retrieve(self, request: Request, *args, **kwargs) -> Response:
        return super().retrieve(request, *args, **kwargs)

    @extend_schema(
        summary="Update {to_title(app)}",
        description="Updates an existing {app}.",
    )
    def update(self, request: Request, *args, **kwargs) -> Response:
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=kwargs.pop("partial", False))
        serializer.is_valid(raise_exception=True)
        updated = {pascal}Service.update(instance=instance, **serializer.validated_data)
        return Response({pascal}Serializer(updated).data)

    @extend_schema(
        summary="Delete {to_title(app)}",
        description="Deletes a {app}.",
    )
    def destroy(self, request: Request, *args, **kwargs) -> Response:
        instance = self.get_object()
        {pascal}Service.delete(instance=instance)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        summary="Activate {to_title(app)}",
        description="Activates a deactivated {app}.",
    )
    @action(detail=True, methods=["post"], url_path="activate")
    def activate(self, request: Request, pk=None) -> Response:
        instance = self.get_object()
        instance.activate()
        return Response({pascal}Serializer(instance).data)

    @extend_schema(
        summary="Deactivate {to_title(app)}",
        description="Deactivates an active {app}.",
    )
    @action(detail=True, methods=["post"], url_path="deactivate")
    def deactivate(self, request: Request, pk=None) -> Response:
        instance = self.get_object()
        instance.deactivate()
        return Response({pascal}Serializer(instance).data)
"""

    def _app_service(self, app: str, pascal: str) -> str:
        return f"""import logging
from typing import Any, Optional
from django.db import transaction
from apps.{app}.models import {pascal}
from apps.{app}.tasks import log_{app}_created

logger = logging.getLogger(__name__)


class {pascal}Service:

    @staticmethod
    @transaction.atomic
    def create(name: str, description: str = "") -> {pascal}:
        \"\"\"Create a new {app} instance.\"\"\"
        instance = {pascal}.objects.create(
            name=name,
            description=description,
        )
        logger.info("{pascal} created: id=%s name=%s", instance.pk, instance.name)
        log_{app}_created.delay(instance.pk)
        return instance

    @staticmethod
    @transaction.atomic
    def update(instance: {pascal}, **kwargs: Any) -> {pascal}:
        \"\"\"Update an existing {app} instance.\"\"\"
        for field, value in kwargs.items():
            setattr(instance, field, value)
        instance.save()
        logger.info("{pascal} updated: id=%s", instance.pk)
        return instance

    @staticmethod
    @transaction.atomic
    def delete(instance: {pascal}) -> None:
        \"\"\"Hard-delete a {app} instance.\"\"\"
        pk = instance.pk
        instance.delete()
        logger.info("{pascal} deleted: id=%s", pk)

    @staticmethod
    @transaction.atomic
    def soft_delete(instance: {pascal}) -> {pascal}:
        \"\"\"Soft-delete by deactivating.\"\"\"
        instance.deactivate()
        logger.info("{pascal} deactivated: id=%s", instance.pk)
        return instance
"""

    def _app_selector(self, app: str, pascal: str) -> str:
        return f"""from typing import Optional
from django.db.models import QuerySet
from apps.{app}.models import {pascal}


class {pascal}Selector:

    @staticmethod
    def get_by_id(pk: int) -> {pascal}:
        \"\"\"Return a {app} by primary key or raise DoesNotExist.\"\"\"
        return {pascal}.objects.get(pk=pk)

    @staticmethod
    def get_by_id_or_none(pk: int) -> Optional[{pascal}]:
        \"\"\"Return a {app} by primary key or None.\"\"\"
        try:
            return {pascal}.objects.get(pk=pk)
        except {pascal}.DoesNotExist:
            return None

    @staticmethod
    def list_all() -> QuerySet:
        \"\"\"Return all {app}s.\"\"\"
        return {pascal}.objects.all()

    @staticmethod
    def list_active() -> QuerySet:
        \"\"\"Return only active {app}s.\"\"\"
        return {pascal}.objects.filter(is_active=True)

    @staticmethod
    def filter_by_name(name: str) -> QuerySet:
        \"\"\"Return {app}s whose name contains the given string (case-insensitive).\"\"\"
        return {pascal}.objects.filter(name__icontains=name)

    @staticmethod
    def search(query: str) -> QuerySet:
        \"\"\"Full-text search across name and description.\"\"\"
        return {pascal}.objects.filter(
            name__icontains=query
        ) | {pascal}.objects.filter(
            description__icontains=query
        )
"""

    def _app_permission(self, app: str, pascal: str) -> str:
        return f"""from rest_framework.permissions import BasePermission, IsAdminUser, SAFE_METHODS
from rest_framework.request import Request
from rest_framework.views import View


class Is{pascal}Owner(BasePermission):
    \"\"\"Allow access only to the owner of the object.\"\"\"

    def has_object_permission(self, request: Request, view: View, obj) -> bool:
        # Adjust this logic based on your ownership model.
        # Example: if the model has a 'user' FK, check request.user == obj.user
        return True


class Is{pascal}AdminOrReadOnly(BasePermission):
    \"\"\"Allow read to all authenticated, write only to admins.\"\"\"

    def has_permission(self, request: Request, view: View) -> bool:
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return bool(request.user and request.user.is_staff)
"""

    def _app_filter(self, app: str, pascal: str) -> str:
        return f"""import django_filters
from apps.{app}.models import {pascal}


class {pascal}Filter(django_filters.FilterSet):
    name = django_filters.CharFilter(lookup_expr="icontains", label="Name contains")
    description = django_filters.CharFilter(lookup_expr="icontains", label="Description contains")
    is_active = django_filters.BooleanFilter(label="Is active")
    created_after = django_filters.DateTimeFilter(field_name="created_at", lookup_expr="gte", label="Created after")
    created_before = django_filters.DateTimeFilter(field_name="created_at", lookup_expr="lte", label="Created before")

    class Meta:
        model = {pascal}
        fields = ["name", "description", "is_active"]
"""

    def _app_tasks(self, app: str, pascal: str) -> str:
        return f"""import logging
from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def log_{app}_created(self, {app}_id: int) -> None:
    \"\"\"Async task triggered after a {app} is created.\"\"\"
    try:
        from apps.{app}.models import {pascal}
        instance = {pascal}.objects.get(pk={app}_id)
        logger.info("Async: {pascal} created — id=%s name=%s", instance.pk, instance.name)
        # Add post-creation side effects here: send email, emit event, etc.
    except {pascal}.DoesNotExist:
        logger.warning("Async: {pascal} id=%s not found", {app}_id)
    except Exception as exc:
        logger.error("Async: Error processing {app} id=%s: %s", {app}_id, exc)
        raise self.retry(exc=exc)


@shared_task
def cleanup_inactive_{app}s() -> int:
    \"\"\"Periodic task to clean up old inactive {app}s.\"\"\"
    from apps.{app}.models import {pascal}
    from django.utils import timezone
    from datetime import timedelta

    cutoff = timezone.now() - timedelta(days=90)
    deleted_count, _ = {pascal}.objects.filter(
        is_active=False,
        updated_at__lt=cutoff,
    ).delete()
    logger.info("Cleanup: deleted %d inactive {app}s", deleted_count)
    return deleted_count
"""

    def _test_models(self, app: str, pascal: str) -> str:
        return f"""import pytest
from django.test import TestCase
from apps.{app}.models import {pascal}


class Test{pascal}Model(TestCase):

    def test_create_{app}(self):
        instance = {pascal}.objects.create(name="Test {to_title(app)}", description="A test description")
        self.assertEqual(instance.name, "Test {to_title(app)}")
        self.assertEqual(instance.description, "A test description")
        self.assertTrue(instance.is_active)
        self.assertIsNotNone(instance.created_at)
        self.assertIsNotNone(instance.updated_at)

    def test_{app}_str(self):
        instance = {pascal}(name="My {to_title(app)}")
        self.assertEqual(str(instance), "My {to_title(app)}")

    def test_deactivate_{app}(self):
        instance = {pascal}.objects.create(name="Active {to_title(app)}")
        self.assertTrue(instance.is_active)
        instance.deactivate()
        self.assertFalse(instance.is_active)

    def test_activate_{app}(self):
        instance = {pascal}.objects.create(name="Inactive {to_title(app)}", is_active=False)
        self.assertFalse(instance.is_active)
        instance.activate()
        self.assertTrue(instance.is_active)

    def test_{app}_default_ordering(self):
        {pascal}.objects.create(name="First")
        {pascal}.objects.create(name="Second")
        items = list({pascal}.objects.all())
        # Default ordering is -created_at, so newest first
        self.assertGreaterEqual(items[0].created_at, items[1].created_at)
"""

    def _test_views(self, app: str, pascal: str) -> str:
        p = self.project_name
        return f"""import pytest
from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status
from apps.{app}.models import {pascal}

User = get_user_model()


class Test{pascal}ViewSet(TestCase):

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="testuser",
            password="testpass123",
            email="test@example.com",
        )
        self.client.force_authenticate(user=self.user)
        self.base_url = "/api/{app}/{{}}s/".format("")

    def _url(self, pk=None):
        if pk:
            return f"/api/{app}/{app}s/{{pk}}/"
        return "/api/{app}/{app}s/"

    def test_list_{app}s(self):
        {pascal}.objects.create(name="Item 1")
        {pascal}.objects.create(name="Item 2")
        response = self.client.get(self._url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("results", response.data)

    def test_create_{app}(self):
        data = {{"name": "New {to_title(app)}", "description": "A description"}}
        response = self.client.post(self._url(), data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["name"], "New {to_title(app)}")

    def test_retrieve_{app}(self):
        instance = {pascal}.objects.create(name="Retrieve Me")
        response = self.client.get(self._url(pk=instance.pk))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Retrieve Me")

    def test_update_{app}(self):
        instance = {pascal}.objects.create(name="Old Name")
        data = {{"name": "New Name", "description": "Updated"}}
        response = self.client.put(self._url(pk=instance.pk), data, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "New Name")

    def test_partial_update_{app}(self):
        instance = {pascal}.objects.create(name="Partial Name")
        data = {{"description": "Only description updated"}}
        response = self.client.patch(self._url(pk=instance.pk), data, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["description"], "Only description updated")

    def test_delete_{app}(self):
        instance = {pascal}.objects.create(name="Delete Me")
        response = self.client.delete(self._url(pk=instance.pk))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse({pascal}.objects.filter(pk=instance.pk).exists())

    def test_unauthenticated_access(self):
        self.client.force_authenticate(user=None)
        response = self.client.get(self._url())
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_create_{app}_missing_name(self):
        data = {{"description": "No name"}}
        response = self.client.post(self._url(), data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
"""

    def _test_services(self, app: str, pascal: str) -> str:
        return f"""import pytest
from django.test import TestCase
from apps.{app}.models import {pascal}
from apps.{app}.services import {pascal}Service


class Test{pascal}Service(TestCase):

    def test_create_{app}(self):
        instance = {pascal}Service.create(name="Service Created", description="desc")
        self.assertIsInstance(instance, {pascal})
        self.assertEqual(instance.name, "Service Created")
        self.assertTrue(instance.is_active)

    def test_update_{app}(self):
        instance = {pascal}.objects.create(name="Original")
        updated = {pascal}Service.update(instance=instance, name="Updated Name")
        self.assertEqual(updated.name, "Updated Name")
        instance.refresh_from_db()
        self.assertEqual(instance.name, "Updated Name")

    def test_delete_{app}(self):
        instance = {pascal}.objects.create(name="To Delete")
        pk = instance.pk
        {pascal}Service.delete(instance=instance)
        self.assertFalse({pascal}.objects.filter(pk=pk).exists())

    def test_soft_delete_{app}(self):
        instance = {pascal}.objects.create(name="To Soft Delete")
        {pascal}Service.soft_delete(instance=instance)
        instance.refresh_from_db()
        self.assertFalse(instance.is_active)
"""

    # ------------------------------------------------------------------
    # Common module
    # ------------------------------------------------------------------

    def _create_common(self) -> None:
        r = self.root
        common = f"{r}/common"
        write_empty_init(common)
        write_file(f"{common}/exceptions.py", self._common_exceptions())
        write_file(f"{common}/middleware.py", self._common_middleware())
        write_file(f"{common}/pagination.py", self._common_pagination())
        write_file(f"{common}/permissions.py", self._common_permissions())
        write_file(f"{common}/responses.py", self._common_responses())
        write_file(f"{common}/logging.py", self._common_logging())
        write_file(f"{common}/health.py", self._common_health())
        write_file(f"{common}/utils.py", self._common_utils())

    def _common_exceptions(self) -> str:
        return """import logging
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import (
    APIException,
    AuthenticationFailed,
    NotAuthenticated,
    PermissionDenied,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def custom_exception_handler(exc, context):
    \"\"\"
    Custom DRF exception handler that returns a consistent JSON error format:

    {
        "success": false,
        "error": {
            "code": "validation_error",
            "message": "...",
            "details": {...}
        }
    }
    \"\"\"
    # Convert Django ValidationError to DRF ValidationError
    if isinstance(exc, DjangoValidationError):
        exc = ValidationError(detail=exc.message_dict if hasattr(exc, "message_dict") else exc.messages)

    response = exception_handler(exc, context)

    if response is None:
        logger.exception("Unhandled exception in view %s", context.get("view"))
        return Response(
            {
                "success": False,
                "error": {
                    "code": "internal_server_error",
                    "message": "An unexpected error occurred. Please try again later.",
                    "details": {},
                },
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    error_code = _get_error_code(exc)
    message = _get_error_message(exc, response)

    response.data = {
        "success": False,
        "error": {
            "code": error_code,
            "message": message,
            "details": _get_details(exc, response),
        },
    }

    return response


def _get_error_code(exc) -> str:
    if hasattr(exc, "default_code"):
        return exc.default_code
    return type(exc).__name__.lower().replace(" ", "_")


def _get_error_message(exc, response) -> str:
    if isinstance(exc, ValidationError):
        return "Validation failed. Please check the submitted data."
    if isinstance(exc, NotAuthenticated):
        return "Authentication credentials were not provided."
    if isinstance(exc, AuthenticationFailed):
        return "Invalid authentication credentials."
    if isinstance(exc, PermissionDenied):
        return "You do not have permission to perform this action."
    if isinstance(exc, Http404):
        return "The requested resource was not found."
    if hasattr(exc, "detail"):
        detail = exc.detail
        if isinstance(detail, str):
            return detail
        if isinstance(detail, list) and len(detail) == 1:
            return str(detail[0])
    return "An error occurred."


def _get_details(exc, response) -> dict:
    if isinstance(exc, ValidationError):
        return response.data if isinstance(response.data, dict) else {"errors": response.data}
    return {}
"""

    def _common_middleware(self) -> str:
        return """import logging
import time
import uuid
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)


class RequestLoggingMiddleware(MiddlewareMixin):
    \"\"\"Logs every request with method, path, status, and duration.\"\"\"

    def process_request(self, request):
        request._start_time = time.monotonic()
        request._request_id = str(uuid.uuid4())
        request.META["HTTP_X_REQUEST_ID"] = request._request_id

    def process_response(self, request, response):
        duration_ms = 0
        if hasattr(request, "_start_time"):
            duration_ms = round((time.monotonic() - request._start_time) * 1000, 2)

        request_id = getattr(request, "_request_id", "-")

        logger.info(
            "%s %s %s %s %.2fms",
            request.method,
            request.get_full_path(),
            response.status_code,
            request_id,
            duration_ms,
        )

        response["X-Request-ID"] = request_id
        response["X-Response-Time"] = f"{duration_ms}ms"
        return response
"""

    def _common_pagination(self) -> str:
        return """from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class StandardResultsPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 200
    page_query_param = "page"

    def get_paginated_response(self, data):
        return Response(
            {
                "success": True,
                "pagination": {
                    "count": self.page.paginator.count,
                    "total_pages": self.page.paginator.num_pages,
                    "current_page": self.page.number,
                    "page_size": self.get_page_size(self.request),
                    "next": self.get_next_link(),
                    "previous": self.get_previous_link(),
                },
                "results": data,
            }
        )

    def get_paginated_response_schema(self, schema):
        return {
            "type": "object",
            "properties": {
                "success": {"type": "boolean"},
                "pagination": {
                    "type": "object",
                    "properties": {
                        "count": {"type": "integer"},
                        "total_pages": {"type": "integer"},
                        "current_page": {"type": "integer"},
                        "page_size": {"type": "integer"},
                        "next": {"type": "string", "nullable": True},
                        "previous": {"type": "string", "nullable": True},
                    },
                },
                "results": schema,
            },
        }


class LargeResultsPagination(PageNumberPagination):
    page_size = 100
    page_size_query_param = "page_size"
    max_page_size = 1000
"""

    def _common_permissions(self) -> str:
        return """from rest_framework.permissions import BasePermission, SAFE_METHODS
from rest_framework.request import Request
from rest_framework.views import View


class IsAdminOrReadOnly(BasePermission):
    \"\"\"Allow read-only access to authenticated users; write access to admins.\"\"\"

    def has_permission(self, request: Request, view: View) -> bool:
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return bool(request.user and request.user.is_staff)


class IsOwnerOrAdmin(BasePermission):
    \"\"\"Allow access to object owner or admin staff.\"\"\"

    def has_object_permission(self, request: Request, view: View, obj) -> bool:
        if request.user and request.user.is_staff:
            return True
        if hasattr(obj, "user"):
            return obj.user == request.user
        if hasattr(obj, "owner"):
            return obj.owner == request.user
        return False


class IsStaffUser(BasePermission):
    \"\"\"Allow access only to staff users.\"\"\"

    def has_permission(self, request: Request, view: View) -> bool:
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)
"""

    def _common_responses(self) -> str:
        return """from typing import Any, Optional
from rest_framework import status
from rest_framework.response import Response


def success_response(
    data: Any = None,
    message: str = "Success",
    status_code: int = status.HTTP_200_OK,
) -> Response:
    \"\"\"Return a standardised success response.\"\"\"
    payload = {"success": True, "message": message}
    if data is not None:
        payload["data"] = data
    return Response(payload, status=status_code)


def error_response(
    message: str = "An error occurred",
    code: str = "error",
    details: Optional[dict] = None,
    status_code: int = status.HTTP_400_BAD_REQUEST,
) -> Response:
    \"\"\"Return a standardised error response.\"\"\"
    payload = {
        "success": False,
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        },
    }
    return Response(payload, status=status_code)


def created_response(data: Any, message: str = "Created successfully") -> Response:
    return success_response(data=data, message=message, status_code=status.HTTP_201_CREATED)


def no_content_response() -> Response:
    return Response(status=status.HTTP_204_NO_CONTENT)
"""

    def _common_logging(self) -> str:
        return """import logging
import json
from typing import Any


class StructuredLogger:
    \"\"\"A structured logging wrapper that outputs JSON-compatible log entries.\"\"\"

    def __init__(self, name: str):
        self.logger = logging.getLogger(name)

    def _log(self, level: int, message: str, **context: Any) -> None:
        extra = {"structured": context} if context else {}
        self.logger.log(level, message, extra=extra)

    def info(self, message: str, **context: Any) -> None:
        self._log(logging.INFO, message, **context)

    def warning(self, message: str, **context: Any) -> None:
        self._log(logging.WARNING, message, **context)

    def error(self, message: str, **context: Any) -> None:
        self._log(logging.ERROR, message, **context)

    def debug(self, message: str, **context: Any) -> None:
        self._log(logging.DEBUG, message, **context)

    def critical(self, message: str, **context: Any) -> None:
        self._log(logging.CRITICAL, message, **context)


def get_logger(name: str) -> StructuredLogger:
    \"\"\"Get a structured logger for the given module name.\"\"\"
    return StructuredLogger(name)
"""

    def _common_health(self) -> str:
        return """import time
from django.db import connection, OperationalError
from django.core.cache import cache
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    \"\"\"Health check endpoint for load balancers and monitoring tools.\"\"\"
    checks = {}
    overall_status = "healthy"
    http_status = status.HTTP_200_OK

    # Database check
    try:
        start = time.monotonic()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        checks["database"] = {
            "status": "healthy",
            "response_time_ms": round((time.monotonic() - start) * 1000, 2),
        }
    except OperationalError as e:
        checks["database"] = {"status": "unhealthy", "error": str(e)}
        overall_status = "unhealthy"
        http_status = status.HTTP_503_SERVICE_UNAVAILABLE

    # Cache check
    try:
        start = time.monotonic()
        cache_key = "_health_check_ping"
        cache.set(cache_key, "pong", timeout=5)
        result = cache.get(cache_key)
        if result == "pong":
            checks["cache"] = {
                "status": "healthy",
                "response_time_ms": round((time.monotonic() - start) * 1000, 2),
            }
        else:
            checks["cache"] = {"status": "unhealthy", "error": "Cache read/write mismatch"}
            overall_status = "degraded"
    except Exception as e:
        checks["cache"] = {"status": "unhealthy", "error": str(e)}
        overall_status = "degraded"

    return Response(
        {
            "status": overall_status,
            "checks": checks,
        },
        status=http_status,
    )
"""

    def _common_utils(self) -> str:
        return """import hashlib
import secrets
import string
from typing import Any, Optional
from django.utils.text import slugify as django_slugify


def generate_token(length: int = 32) -> str:
    \"\"\"Generate a cryptographically secure random token.\"\"\"
    return secrets.token_urlsafe(length)


def generate_short_code(length: int = 8) -> str:
    \"\"\"Generate a short random alphanumeric code.\"\"\"
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def slugify(value: str, allow_unicode: bool = False) -> str:
    \"\"\"Convert value to a slug.\"\"\"
    return django_slugify(value, allow_unicode=allow_unicode)


def hash_value(value: str, salt: str = "") -> str:
    \"\"\"Return a SHA-256 hash of the given value.\"\"\"
    combined = f"{value}{salt}".encode("utf-8")
    return hashlib.sha256(combined).hexdigest()


def chunk_list(lst: list, size: int) -> list:
    \"\"\"Split a list into chunks of the given size.\"\"\"
    return [lst[i : i + size] for i in range(0, len(lst), size)]


def flatten(nested: list) -> list:
    \"\"\"Flatten a list of lists.\"\"\"
    return [item for sublist in nested for item in sublist]


def safe_int(value: Any, default: int = 0) -> int:
    \"\"\"Safely convert a value to int, returning default on failure.\"\"\"
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def safe_float(value: Any, default: float = 0.0) -> float:
    \"\"\"Safely convert a value to float, returning default on failure.\"\"\"
    try:
        return float(value)
    except (TypeError, ValueError):
        return default
"""

    # ------------------------------------------------------------------
    # Scripts
    # ------------------------------------------------------------------

    def _create_scripts(self) -> None:
        r = self.root
        scripts = f"{r}/scripts"
        make_dir(scripts)
        write_file(f"{scripts}/wait_for_db.py", self._wait_for_db())
        write_file(f"{scripts}/entrypoint.sh", self._entrypoint_sh())

    def _wait_for_db(self) -> str:
        p = self.project_name
        return """#!/usr/bin/env python
\"\"\"
Wait for the database to be available before starting the app.
Usage: python scripts/wait_for_db.py
\"\"\"
import os
import sys
import time
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", os.environ.get("DJANGO_SETTINGS_MODULE", "settings.dev"))


def wait_for_db(max_retries: int = 30, retry_interval: int = 2) -> None:
    django.setup()
    from django.db import connections
    from django.db.utils import OperationalError

    db_conn = connections["default"]
    retries = 0
    while retries < max_retries:
        try:
            db_conn.ensure_connection()
            print("Database is available.")
            return
        except OperationalError:
            retries += 1
            print(f"Database unavailable, waiting {retry_interval}s... ({retries}/{max_retries})")
            time.sleep(retry_interval)

    print("Could not connect to the database. Exiting.")
    sys.exit(1)


if __name__ == "__main__":
    wait_for_db()
""".replace("settings.dev", f"{p}.settings.dev")

    def _entrypoint_sh(self) -> str:
        p = self.project_name
        return f"""#!/bin/bash
set -e

echo "Waiting for database..."
python scripts/wait_for_db.py

if [ $# -eq 0 ] || [ "${{1#-}}" != "$1" ]; then
    set -- gunicorn {p}.wsgi:application \\
        --bind 0.0.0.0:8000 \\
        --workers 4 \\
        --worker-class sync \\
        --timeout 120 \\
        --access-logfile - \\
        --error-logfile - \\
        --log-level info "$@"
fi

if [ "$1" = "gunicorn" ]; then
    echo "Running migrations..."
    python manage.py migrate --noinput

    echo "Collecting static files..."
    python manage.py collectstatic --noinput
fi

exec "$@"
"""
