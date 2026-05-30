
import os
from typing import List
from backend_cli.generators import BaseGenerator
from backend_cli.utils.file_writer import write_file, make_dir, write_empty_init
from backend_cli.utils.naming import to_pascal_case, to_title
from backend_cli.exceptions import GeneratorError


class DRFMicroservicesGenerator(BaseGenerator):
    def __init__(self, project_name: str, apps: List[str]):
        super().__init__(project_name, apps)
        self.root = project_name

    def generate(self) -> None:
        try:
            self._create_root_files()
            self._create_gateway()
            self._create_shared()
            for service in self.apps:
                self._create_service(service)
        except OSError as e:
            raise GeneratorError(f"File system error: {e}") from e

    # ------------------------------------------------------------------
    # Root-level files
    # ------------------------------------------------------------------

    def _create_root_files(self) -> None:
        r = self.root
        write_file(f"{r}/docker-compose.yml", self._docker_compose())
        write_file(f"{r}/.gitignore", self._gitignore())
        write_file(f"{r}/README.md", self._readme())
        write_file(f"{r}/Makefile", self._makefile())

    def _docker_compose(self) -> str:
        p = self.project_name
        services_yml = ""
        nginx_deps = ""
        for svc in self.apps:
            port_offset = 8001 + self.apps.index(svc)
            services_yml += f"""
  {svc}_service:
    build: ./services/{svc}_service
    volumes:
      - ./services/{svc}_service:/app
    env_file:
      - ./services/{svc}_service/.env
    ports:
      - "{port_offset}:8000"
    depends_on:
      {svc}_db:
        condition: service_healthy
      redis:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/{svc}/health/"]
      interval: 5s
      timeout: 5s
      retries: 10
      start_period: 30s

  {svc}_db:
    image: postgres:15-alpine
    environment:
      POSTGRES_DB: {svc}_db
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
    volumes:
      - {svc}_db_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 5s
      timeout: 5s
      retries: 5

  {svc}_celery:
    build: ./services/{svc}_service
    command: celery -A {svc}_service worker -l info
    volumes:
      - ./services/{svc}_service:/app
    env_file:
      - ./services/{svc}_service/.env
    depends_on:
      {svc}_service:
        condition: service_healthy
      redis:
        condition: service_healthy
"""
            nginx_deps += f"      - {svc}_service\n"

        volumes_yml = "\n".join(f"  {svc}_db_data:" for svc in self.apps)

        return f"""version: "3.9"

services:
  nginx:
    image: nginx:alpine
    ports:
      - "8000:80"
    volumes:
      - ./gateway/nginx.conf:/etc/nginx/nginx.conf:ro
    depends_on:
{nginx_deps}
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 5s
      retries: 5
{services_yml}
volumes:
{volumes_yml}
"""

    def _gitignore(self) -> str:
        return """__pycache__/
*.py[cod]
*$py.class
*.egg-info/
dist/
build/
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
"""

    def _readme(self) -> str:
        p = self.project_name
        title = to_title(p)
        services_list = "\n".join(f"- `{s}_service` — port {8001 + i}" for i, s in enumerate(self.apps))
        return f"""# {title} — Microservices

A production-ready Django REST Framework microservices project.

## Services

{services_list}

## Architecture

```
nginx (port 8000) → routes by path prefix to each service
Each service has its own PostgreSQL database and Celery worker
Shared Redis instance for caching and messaging
```

## Quick Start

```bash
docker compose up --build
```

## Service URLs

Each service is available at:
- `http://localhost:8000/api/<service>/` — via Nginx gateway

## Individual Service Development

```bash
cd services/<service>_service
cp .env.example .env
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```
"""

    def _makefile(self) -> str:
        up_cmds = "\n\t".join(
            f"docker compose up --build {svc}_service" for svc in self.apps
        )
        return f""".PHONY: up down logs build

up:
\tdocker compose up --build

down:
\tdocker compose down -v

logs:
\tdocker compose logs -f

build:
\tdocker compose build
"""

    # ------------------------------------------------------------------
    # Gateway (Nginx)
    # ------------------------------------------------------------------

    def _create_gateway(self) -> None:
        r = self.root
        gateway = f"{r}/gateway"
        make_dir(gateway)
        write_file(f"{gateway}/nginx.conf", self._nginx_conf())

    def _nginx_conf(self) -> str:
        upstreams = ""
        locations = ""
        for i, svc in enumerate(self.apps):
            port = 8001 + i
            upstreams += f"""
    upstream {svc}_service {{
        server {svc}_service:8000;
    }}
"""
            locations += f"""
        location /api/{svc}/ {{
            proxy_pass http://{svc}_service;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_connect_timeout 60s;
            proxy_read_timeout 60s;
        }}
"""
        return f"""events {{
    worker_connections 1024;
}}

http {{
    include /etc/nginx/mime.types;
    default_type application/octet-stream;

    log_format main '$remote_addr - $remote_user [$time_local] "$request" '
                    '$status $body_bytes_sent "$http_referer" '
                    '"$http_user_agent"';

    access_log /var/log/nginx/access.log main;
    error_log /var/log/nginx/error.log warn;

    sendfile on;
    keepalive_timeout 65;
    client_max_body_size 20M;
{upstreams}
    server {{
        listen 80;
        server_name _;
{locations}
        location /health {{
            return 200 '{{"status": "ok"}}';
            add_header Content-Type application/json;
        }}

        error_page 502 503 504 /50x.html;
        location = /50x.html {{
            root /usr/share/nginx/html;
        }}
    }}
}}
"""

    # ------------------------------------------------------------------
    # Shared contracts / event schemas
    # ------------------------------------------------------------------

    def _create_shared(self) -> None:
        r = self.root
        shared = f"{r}/shared"
        write_empty_init(shared)
        contracts = f"{shared}/contracts"
        write_empty_init(contracts)
        write_file(f"{contracts}/events.py", self._shared_events())
        write_file(f"{contracts}/base_schema.py", self._shared_base_schema())

    def _shared_events(self) -> str:
        event_classes = "\n\n".join(
            f"""class {to_pascal_case(svc)}CreatedEvent(BaseEvent):
    resource_type: str = "{svc}"
    name: str
    description: str = ""


class {to_pascal_case(svc)}DeletedEvent(BaseEvent):
    resource_type: str = "{svc}"
    deleted_id: int"""
            for svc in self.apps
        )
        return f"""\"\"\"
Shared event/contract schemas for inter-service communication.
These are used for message queue events (e.g., via Redis pub/sub or a message broker).
\"\"\"
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict
import uuid


@dataclass
class BaseEvent:
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    resource_type: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {{k: v for k, v in self.__dict__.items()}}


{event_classes}
"""

    def _shared_base_schema(self) -> str:
        return """\"\"\"
Base Pydantic schemas shared across services.
\"\"\"
from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class BaseResourceSchema(BaseModel):
    id: int
    name: str
    description: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PaginatedResponse(BaseModel):
    success: bool = True
    count: int
    next: Optional[str] = None
    previous: Optional[str] = None
    results: list
"""

    # ------------------------------------------------------------------
    # Individual service (full DRF project per service)
    # ------------------------------------------------------------------

    def _create_service(self, service: str) -> None:
        r = self.root
        pascal = to_pascal_case(service)
        svc_root = f"{r}/services/{service}_service"
        svc_pkg = f"{svc_root}/{service}_service"

        # Root files
        write_file(f"{svc_root}/manage.py", self._svc_manage_py(service))
        write_file(f"{svc_root}/requirements.txt", self._svc_requirements())
        write_file(f"{svc_root}/Dockerfile", self._svc_dockerfile())
        write_file(f"{svc_root}/.env.example", self._svc_env_example(service))
        write_file(f"{svc_root}/.gitignore", self._gitignore())
        write_file(f"{svc_root}/pyproject.toml", self._svc_pyproject(service))

        # Service package
        write_empty_init(svc_pkg)
        write_file(f"{svc_pkg}/wsgi.py", self._svc_wsgi(service))
        write_file(f"{svc_pkg}/asgi.py", self._svc_asgi(service))
        write_file(f"{svc_pkg}/urls.py", self._svc_urls(service))
        write_file(f"{svc_pkg}/celery.py", self._svc_celery(service))

        # Settings
        settings_dir = f"{svc_pkg}/settings"
        write_empty_init(settings_dir)
        write_file(f"{settings_dir}/base.py", self._svc_settings_base(service))
        write_file(f"{settings_dir}/dev.py", self._svc_settings_dev(service))
        write_file(f"{settings_dir}/prod.py", self._svc_settings_prod(service))
        write_file(f"{settings_dir}/test.py", self._svc_settings_test(service))

        # App
        app_dir = f"{svc_root}/app"
        write_empty_init(app_dir)
        write_file(f"{app_dir}/admin.py", self._svc_admin(service, pascal))
        write_file(f"{app_dir}/apps.py", self._svc_apps_config(service, pascal))
        write_file(f"{app_dir}/urls.py", self._svc_app_urls(service, pascal))

        models_dir = f"{app_dir}/models"
        write_empty_init(models_dir)
        write_file(f"{models_dir}/{service}.py", self._svc_model(service, pascal))
        write_file(f"{models_dir}/__init__.py", f"from app.models.{service} import {pascal}  # noqa: F401\n")

        ser_dir = f"{app_dir}/serializers"
        write_empty_init(ser_dir)
        write_file(f"{ser_dir}/{service}_serializer.py", self._svc_serializer(service, pascal))
        write_file(f"{ser_dir}/__init__.py", f"from app.serializers.{service}_serializer import {pascal}Serializer, {pascal}CreateSerializer, {pascal}UpdateSerializer  # noqa: F401\n")

        views_dir = f"{app_dir}/views"
        write_empty_init(views_dir)
        write_file(f"{views_dir}/{service}_view.py", self._svc_view(service, pascal))
        write_file(f"{views_dir}/__init__.py", f"from app.views.{service}_view import {pascal}ViewSet  # noqa: F401\n")

        svc_dir = f"{app_dir}/services"
        write_empty_init(svc_dir)
        write_file(f"{svc_dir}/{service}_service.py", self._svc_service(service, pascal))
        write_file(f"{svc_dir}/__init__.py", f"from app.services.{service}_service import {pascal}Service  # noqa: F401\n")

        tasks_dir = f"{app_dir}/tasks"
        write_empty_init(tasks_dir)
        write_file(f"{tasks_dir}/{service}_tasks.py", self._svc_tasks(service, pascal))

        mig_dir = f"{app_dir}/migrations"
        write_empty_init(mig_dir)

        tests_dir = f"{app_dir}/tests"
        write_empty_init(tests_dir)
        write_file(f"{tests_dir}/test_models.py", self._svc_test_models(service, pascal))
        write_file(f"{tests_dir}/test_views.py", self._svc_test_views(service, pascal))

        # Common
        common_dir = f"{svc_root}/common"
        write_empty_init(common_dir)
        write_file(f"{common_dir}/exceptions.py", self._svc_common_exceptions())
        write_file(f"{common_dir}/pagination.py", self._svc_common_pagination())
        write_file(f"{common_dir}/health.py", self._svc_common_health())
        write_file(f"{common_dir}/middleware.py", self._svc_common_middleware())

        # Scripts
        scripts_dir = f"{svc_root}/scripts"
        make_dir(scripts_dir)
        write_file(f"{scripts_dir}/entrypoint.sh", self._svc_entrypoint(service))
        write_file(f"{scripts_dir}/wait_for_db.py", self._svc_wait_for_db(service))

    def _svc_manage_py(self, service: str) -> str:
        return f"""#!/usr/bin/env python
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "{service}_service.settings.dev")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError("Couldn't import Django.") from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
"""

    def _svc_requirements(self) -> str:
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
django-cors-headers>=4.3
whitenoise>=6.6
requests>=2.31
pytest>=7.4
pytest-django>=4.7
"""

    def _svc_dockerfile(self) -> str:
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

    def _svc_env_example(self, service: str) -> str:
        return f"""DJANGO_SETTINGS_MODULE={service}_service.settings.dev
SECRET_KEY=change-me-in-production
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1,{service}_service

DB_NAME={service}_db
DB_USER=postgres
DB_PASSWORD=postgres
DB_HOST={service}_db
DB_PORT=5432

REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/1
CELERY_RESULT_BACKEND=redis://redis:6379/2

CORS_ALLOWED_ORIGINS=http://localhost:3000,http://localhost:8000
"""

    def _svc_pyproject(self, service: str) -> str:
        return f"""[tool.pytest.ini_options]
DJANGO_SETTINGS_MODULE = "{service}_service.settings.test"
python_files = ["test_*.py"]
python_classes = ["Test*"]
python_functions = ["test_*"]

[tool.black]
line-length = 88
target-version = ["py311"]

[tool.isort]
profile = "black"
"""

    def _svc_wsgi(self, service: str) -> str:
        return f"""import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "{service}_service.settings.dev")
application = get_wsgi_application()
"""

    def _svc_asgi(self, service: str) -> str:
        return f"""import os
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "{service}_service.settings.dev")
application = get_asgi_application()
"""

    def _svc_urls(self, service: str) -> str:
        return f"""from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView
from common.health import health_check

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/{service}/health/", health_check, name="health-check"),
    path("api/{service}/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/{service}/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/{service}/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    path("api/{service}/", include("app.urls")),
]
"""

    def _svc_celery(self, service: str) -> str:
        return f"""import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "{service}_service.settings.dev")

app = Celery("{service}_service")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
"""

    def _svc_settings_base(self, service: str) -> str:
        return f"""import os
from pathlib import Path
import environ

env = environ.Env()
BASE_DIR = Path(__file__).resolve().parent.parent.parent
environ.Env.read_env(os.path.join(BASE_DIR, ".env"))

SECRET_KEY = env("SECRET_KEY", default="unsafe-secret-key")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt",
    "drf_spectacular",
    "django_filters",
    "corsheaders",
    "app",
]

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

ROOT_URLCONF = "{service}_service.urls"
WSGI_APPLICATION = "{service}_service.wsgi.application"

TEMPLATES = [
    {{
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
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
        "NAME": env("DB_NAME", default="{service}_db"),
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
        "OPTIONS": {{"CLIENT_CLASS": "django_redis.client.DefaultClient"}},
    }}
}}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

REST_FRAMEWORK = {{
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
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
    "TITLE": "{to_title(service)} Service API",
    "DESCRIPTION": "Microservice for {to_title(service)} domain.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}}

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://localhost:6379/2")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"

CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=["http://localhost:3000"])
"""

    def _svc_settings_dev(self, service: str) -> str:
        return f"""from {service}_service.settings.base import *  # noqa: F401, F403

DEBUG = True
AUTH_PASSWORD_VALIDATORS = []
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
"""

    def _svc_settings_prod(self, service: str) -> str:
        return f"""from {service}_service.settings.base import *  # noqa: F401, F403

DEBUG = False
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
"""

    def _svc_settings_test(self, service: str) -> str:
        return f"""from {service}_service.settings.base import *  # noqa: F401, F403

DATABASES = {{
    "default": {{
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }}
}}
CACHES = {{"default": {{"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}}}
CELERY_TASK_ALWAYS_EAGER = True
AUTH_PASSWORD_VALIDATORS = []
"""

    def _svc_admin(self, service: str, pascal: str) -> str:
        return f"""from django.contrib import admin
from app.models import {pascal}


@admin.register({pascal})
class {pascal}Admin(admin.ModelAdmin):
    list_display = ("id", "name", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name",)
    ordering = ("-created_at",)
"""

    def _svc_apps_config(self, service: str, pascal: str) -> str:
        return f"""from django.apps import AppConfig


class {pascal}Config(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "app"
    verbose_name = "{to_title(service)}"
"""

    def _svc_app_urls(self, service: str, pascal: str) -> str:
        return f"""from django.urls import path, include
from rest_framework.routers import DefaultRouter
from app.views import {pascal}ViewSet

router = DefaultRouter()
router.register(r"", {pascal}ViewSet, basename="{service}")

urlpatterns = [
    path("", include(router.urls)),
]
"""

    def _svc_model(self, service: str, pascal: str) -> str:
        return f"""from django.db import models


class {pascal}(models.Model):
    name = models.CharField(max_length=255, db_index=True)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "app"
        verbose_name = "{to_title(service)}"
        verbose_name_plural = "{to_title(service)}s"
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

    def _svc_serializer(self, service: str, pascal: str) -> str:
        return f"""from rest_framework import serializers
from app.models import {pascal}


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
"""

    def _svc_view(self, service: str, pascal: str) -> str:
        return f"""from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema

from app.models import {pascal}
from app.serializers import {pascal}Serializer, {pascal}CreateSerializer, {pascal}UpdateSerializer
from app.services import {pascal}Service


@extend_schema(tags=["{to_title(service)}"])
class {pascal}ViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return {pascal}.objects.filter(is_active=True)

    def get_serializer_class(self):
        if self.action == "create":
            return {pascal}CreateSerializer
        if self.action in ["update", "partial_update"]:
            return {pascal}UpdateSerializer
        return {pascal}Serializer

    def create(self, request: Request, *args, **kwargs) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        instance = {pascal}Service.create(**serializer.validated_data)
        return Response({pascal}Serializer(instance).data, status=status.HTTP_201_CREATED)

    def update(self, request: Request, *args, **kwargs) -> Response:
        instance = self.get_object()
        serializer = self.get_serializer(
            instance, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        updated = {pascal}Service.update(instance=instance, **serializer.validated_data)
        return Response({pascal}Serializer(updated).data)

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        instance = self.get_object()
        {pascal}Service.delete(instance=instance)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def activate(self, request: Request, pk=None) -> Response:
        instance = self.get_object()
        instance.activate()
        return Response({pascal}Serializer(instance).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request: Request, pk=None) -> Response:
        instance = self.get_object()
        instance.deactivate()
        return Response({pascal}Serializer(instance).data)
"""

    def _svc_service(self, service: str, pascal: str) -> str:
        return f"""import logging
from django.db import transaction
from app.models import {pascal}

logger = logging.getLogger(__name__)


class {pascal}Service:

    @staticmethod
    @transaction.atomic
    def create(name: str, description: str = "") -> {pascal}:
        instance = {pascal}.objects.create(name=name, description=description)
        logger.info("{pascal} created: id=%s", instance.pk)
        return instance

    @staticmethod
    @transaction.atomic
    def update(instance: {pascal}, **kwargs) -> {pascal}:
        for field, value in kwargs.items():
            setattr(instance, field, value)
        instance.save()
        logger.info("{pascal} updated: id=%s", instance.pk)
        return instance

    @staticmethod
    @transaction.atomic
    def delete(instance: {pascal}) -> None:
        pk = instance.pk
        instance.delete()
        logger.info("{pascal} deleted: id=%s", pk)
"""

    def _svc_tasks(self, service: str, pascal: str) -> str:
        return f"""import logging
from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def process_{service}_event(self, {service}_id: int, event_type: str) -> None:
    \"\"\"Handle async events for {pascal}.\"\"\"
    try:
        from app.models import {pascal}
        instance = {pascal}.objects.get(pk={service}_id)
        logger.info("{pascal} event '%s': id=%s", event_type, instance.pk)
    except {pascal}.DoesNotExist:
        logger.warning("{pascal} id=%s not found for event '%s'", {service}_id, event_type)
    except Exception as exc:
        raise self.retry(exc=exc)
"""

    def _svc_test_models(self, service: str, pascal: str) -> str:
        return f"""from django.test import TestCase
from app.models import {pascal}


class Test{pascal}Model(TestCase):

    def test_create_{service}(self):
        instance = {pascal}.objects.create(name="Test", description="desc")
        self.assertEqual(instance.name, "Test")
        self.assertTrue(instance.is_active)

    def test_{service}_str(self):
        instance = {pascal}(name="My {to_title(service)}")
        self.assertEqual(str(instance), "My {to_title(service)}")

    def test_deactivate_{service}(self):
        instance = {pascal}.objects.create(name="Active")
        instance.deactivate()
        self.assertFalse(instance.is_active)
"""

    def _svc_test_views(self, service: str, pascal: str) -> str:
        return f"""from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status
from app.models import {pascal}

User = get_user_model()


class Test{pascal}ViewSet(TestCase):

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="testuser", password="testpass123")
        self.client.force_authenticate(user=self.user)

    def _url(self, pk=None):
        if pk:
            return f"/api/{service}/{{pk}}/"
        return "/api/{service}/"

    def test_list_{service}s(self):
        {pascal}.objects.create(name="Item 1")
        response = self.client.get(self._url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_create_{service}(self):
        data = {{"name": "New {to_title(service)}", "description": "desc"}}
        response = self.client.post(self._url(), data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_unauthenticated(self):
        self.client.force_authenticate(user=None)
        response = self.client.get(self._url())
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
"""

    def _svc_common_exceptions(self) -> str:
        return """import logging
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler
from rest_framework import status

logger = logging.getLogger(__name__)


def custom_exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = ValidationError(detail=exc.messages)

    response = exception_handler(exc, context)

    if response is None:
        logger.exception("Unhandled exception")
        return Response(
            {"success": False, "error": {"code": "internal_server_error", "message": "Unexpected error.", "details": {}}},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    response.data = {
        "success": False,
        "error": {
            "code": getattr(exc, "default_code", "error"),
            "message": str(exc.detail) if hasattr(exc, "detail") else str(exc),
            "details": response.data if isinstance(response.data, dict) else {},
        },
    }
    return response
"""

    def _svc_common_pagination(self) -> str:
        return """from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class StandardResultsPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 200

    def get_paginated_response(self, data):
        return Response({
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
        })
"""

    def _svc_common_health(self) -> str:
        return """import time
from django.db import connection, OperationalError
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    checks = {}
    overall_status = "healthy"
    http_status = status.HTTP_200_OK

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

    return Response({"status": overall_status, "checks": checks}, status=http_status)
"""

    def _svc_common_middleware(self) -> str:
        return """import logging
import time
import uuid
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)


class RequestLoggingMiddleware(MiddlewareMixin):
    def process_request(self, request):
        request._start_time = time.monotonic()
        request._request_id = str(uuid.uuid4())

    def process_response(self, request, response):
        duration_ms = 0
        if hasattr(request, "_start_time"):
            duration_ms = round((time.monotonic() - request._start_time) * 1000, 2)
        logger.info("%s %s %s %.2fms", request.method, request.get_full_path(), response.status_code, duration_ms)
        response["X-Request-ID"] = getattr(request, "_request_id", "-")
        response["X-Response-Time"] = f"{duration_ms}ms"
        return response
"""

    def _svc_entrypoint(self, service: str) -> str:
        return f"""#!/bin/bash
set -e

echo "Waiting for database..."
python scripts/wait_for_db.py

if [ $# -eq 0 ] || [ "${{1#-}}" != "$1" ]; then
    set -- gunicorn {service}_service.wsgi:application \\
        --bind 0.0.0.0:8000 \\
        --workers 4 \\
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

    def _svc_wait_for_db(self, service: str) -> str:
        return f"""#!/usr/bin/env python
import os
import sys
import time

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "{service}_service.settings.dev")


def wait_for_db(max_retries: int = 30, retry_interval: int = 2) -> None:
    import django
    django.setup()
    from django.db import connections
    from django.db.utils import OperationalError

    db_conn = connections["default"]
    for attempt in range(1, max_retries + 1):
        try:
            db_conn.ensure_connection()
            print("Database is available.")
            return
        except OperationalError:
            print(f"Database unavailable, waiting... ({{attempt}}/{{max_retries}})")
            time.sleep(retry_interval)

    print("Could not connect to the database. Exiting.")
    sys.exit(1)


if __name__ == "__main__":
    wait_for_db()
"""
