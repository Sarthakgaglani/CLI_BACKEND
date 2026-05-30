import os
from typing import List
from backend_cli.generators import BaseGenerator
from backend_cli.utils.file_writer import write_file, make_dir, write_empty_init
from backend_cli.utils.naming import to_pascal_case, to_title
from backend_cli.exceptions import GeneratorError


class FastAPIMicroservicesGenerator(BaseGenerator):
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
        for i, svc in enumerate(self.apps):
            port = 8001 + i
            services_yml += f"""
  {svc}_service:
    build: ./services/{svc}_service
    volumes:
      - ./services/{svc}_service:/app
    env_file:
      - ./services/{svc}_service/.env
    ports:
      - "{port}:8000"
    depends_on:
      {svc}_db:
        condition: service_healthy
      redis:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/{svc}/health"]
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
    command: celery -A app.worker worker -l info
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
.pytest_cache/
.coverage
htmlcov/
.mypy_cache/
alembic/versions/*.py
!alembic/versions/.gitkeep
"""

    def _readme(self) -> str:
        p = self.project_name
        title = to_title(p)
        services_list = "\n".join(f"- `{s}_service` — port {8001 + i}" for i, s in enumerate(self.apps))
        return f"""# {title} — FastAPI Microservices

A production-ready FastAPI microservices project.

## Services

{services_list}

## Architecture

```
nginx (port 8000) → routes by path prefix to each service
Each service has its own PostgreSQL database and Celery worker
Shared Redis instance for messaging and caching
```

## Quick Start

```bash
docker compose up --build
```

## Service API Docs

Each service exposes:
- `http://localhost:<port>/docs` — Swagger UI
- `http://localhost:<port>/redoc` — ReDoc
- `http://localhost:8000/api/<service>/` — via Nginx gateway

## Development

```bash
cd services/<service>_service
cp .env.example .env
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```
"""

    def _makefile(self) -> str:
        return """.PHONY: up down logs build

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
    # Gateway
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
    }}
}}
"""

    # ------------------------------------------------------------------
    # Shared
    # ------------------------------------------------------------------

    def _create_shared(self) -> None:
        r = self.root
        shared = f"{r}/shared"
        write_empty_init(shared)
        contracts = f"{shared}/contracts"
        write_empty_init(contracts)
        write_file(f"{contracts}/events.py", self._shared_events())
        write_file(f"{contracts}/schemas.py", self._shared_schemas())

    def _shared_events(self) -> str:
        event_classes = "\n\n".join(
            f"""@dataclass
class {to_pascal_case(svc)}CreatedEvent(BaseEvent):
    resource_type: str = "{svc}"
    name: str = ""
    description: str = ""


@dataclass
class {to_pascal_case(svc)}DeletedEvent(BaseEvent):
    resource_type: str = "{svc}"
    deleted_id: int = 0"""
            for svc in self.apps
        )
        return f"""\"\"\"
Shared event schemas for inter-service communication.
Publish these to Redis pub/sub or a message broker.
\"\"\"
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import uuid


@dataclass
class BaseEvent:
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    resource_type: str = ""

    def to_json(self) -> str:
        return json.dumps(self.__dict__)

    @classmethod
    def from_json(cls, data: str) -> "BaseEvent":
        return cls(**json.loads(data))


{event_classes}
"""

    def _shared_schemas(self) -> str:
        return """\"\"\"
Shared Pydantic schemas for inter-service contracts.
\"\"\"
from datetime import datetime
from typing import Generic, List, Optional, TypeVar
from pydantic import BaseModel

T = TypeVar("T")


class BaseResourceSchema(BaseModel):
    id: int
    name: str
    description: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ServiceResponse(BaseModel, Generic[T]):
    success: bool = True
    data: Optional[T] = None
    message: str = "OK"


class PaginatedResponse(BaseModel, Generic[T]):
    success: bool = True
    pagination: dict
    results: List[T]
"""

    # ------------------------------------------------------------------
    # Individual service
    # ------------------------------------------------------------------

    def _create_service(self, service: str) -> None:
        r = self.root
        pascal = to_pascal_case(service)
        svc_root = f"{r}/services/{service}_service"

        # Root files
        write_file(f"{svc_root}/requirements.txt", self._svc_requirements())
        write_file(f"{svc_root}/Dockerfile", self._svc_dockerfile())
        write_file(f"{svc_root}/.env.example", self._svc_env_example(service))
        write_file(f"{svc_root}/.gitignore", self._gitignore())
        write_file(f"{svc_root}/pyproject.toml", self._svc_pyproject())
        write_file(f"{svc_root}/alembic.ini", self._alembic_ini(service))

        # App package
        app_dir = f"{svc_root}/app"
        write_empty_init(app_dir)
        write_file(f"{app_dir}/main.py", self._svc_main(service, pascal))
        write_file(f"{app_dir}/worker.py", self._svc_worker(service))

        # core/
        core = f"{app_dir}/core"
        write_empty_init(core)
        write_file(f"{core}/config.py", self._svc_config(service))
        write_file(f"{core}/security.py", self._svc_security())
        write_file(f"{core}/dependencies.py", self._svc_dependencies())

        # db/
        db = f"{app_dir}/db"
        write_empty_init(db)
        write_file(f"{db}/session.py", self._svc_db_session())
        write_file(f"{db}/base.py", self._svc_db_base())

        # domain/
        domain = f"{app_dir}/domain"
        write_empty_init(domain)
        write_file(f"{domain}/model.py", self._svc_model(service, pascal))
        write_file(f"{domain}/schema.py", self._svc_schema(service, pascal))
        write_file(f"{domain}/repository.py", self._svc_repository(service, pascal))
        write_file(f"{domain}/service.py", self._svc_service(service, pascal))
        write_file(f"{domain}/routes.py", self._svc_routes(service, pascal))

        # common/
        common = f"{app_dir}/common"
        write_empty_init(common)
        write_file(f"{common}/exceptions.py", self._svc_exceptions())
        write_file(f"{common}/health.py", self._svc_health())
        write_file(f"{common}/middleware.py", self._svc_middleware())
        write_file(f"{common}/pagination.py", self._svc_pagination())

        # alembic/
        alembic_dir = f"{svc_root}/alembic"
        make_dir(f"{alembic_dir}/versions")
        write_file(f"{alembic_dir}/versions/.gitkeep", "")
        write_file(f"{alembic_dir}/env.py", self._alembic_env(service, pascal))
        write_file(f"{alembic_dir}/script.py.mako", self._alembic_mako())

        # scripts/
        scripts = f"{svc_root}/scripts"
        make_dir(scripts)
        write_file(f"{scripts}/entrypoint.sh", self._svc_entrypoint(service))

        # tests/
        tests_dir = f"{svc_root}/tests"
        write_empty_init(tests_dir)
        write_file(f"{tests_dir}/test_routes.py", self._svc_test_routes(service, pascal))
        write_file(f"{tests_dir}/test_service.py", self._svc_test_service(service, pascal))

    def _svc_requirements(self) -> str:
        return """fastapi>=0.110.0
uvicorn[standard]>=0.27.0
sqlalchemy>=2.0.0
asyncpg>=0.29.0
alembic>=1.13.0
pydantic>=2.5.0
pydantic-settings>=2.1.0
python-jose[cryptography]>=3.3.0
passlib[bcrypt]>=1.7.4
python-multipart>=0.0.7
celery[redis]>=5.3
redis>=5.0
httpx>=0.26.0
pytest>=7.4
pytest-asyncio>=0.23.0
pytest-cov>=4.1
black>=23.0
isort>=5.12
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
        return f"""APP_ENV=development
APP_NAME={to_title(service)} Service
APP_VERSION=1.0.0
SECRET_KEY=change-me-in-production
DEBUG=true

DATABASE_URL=postgresql+asyncpg://postgres:postgres@{service}_db:5432/{service}_db
DB_POOL_SIZE=5
DB_MAX_OVERFLOW=10

REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/1
CELERY_RESULT_BACKEND=redis://redis:6379/2

ACCESS_TOKEN_EXPIRE_MINUTES=60
CORS_ORIGINS=http://localhost:3000,http://localhost:8000
"""

    def _svc_pyproject(self) -> str:
        return """[tool.pytest.ini_options]
asyncio_mode = "auto"
python_files = ["test_*.py"]
python_classes = ["Test*"]
python_functions = ["test_*"]
addopts = "-v --tb=short"

[tool.black]
line-length = 88
target-version = ["py311"]

[tool.isort]
profile = "black"
"""

    def _alembic_ini(self, service: str) -> str:
        return f"""[alembic]
script_location = alembic
prepend_sys_path = .
sqlalchemy.url = postgresql+asyncpg://postgres:postgres@localhost:5432/{service}_db

[post_write_hooks]

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console
qualname =

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
"""

    def _svc_main(self, service: str, pascal: str) -> str:
        return f"""from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import settings
from app.common.exceptions import setup_exception_handlers
from app.common.middleware import RequestLoggingMiddleware
from app.common.health import router as health_router
from app.db.session import engine
from app.db.base import Base
from app.domain.routes import router as {service}_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception as e:
        import logging
        logging.getLogger("uvicorn.error").warning(f"Database initialization warning: {{e}}")
    yield
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="{to_title(service)} microservice.",
    docs_url="/api/{service}/docs",
    redoc_url="/api/{service}/redoc",
    openapi_url="/api/{service}/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["*"])
app.add_middleware(RequestLoggingMiddleware)

setup_exception_handlers(app)

app.include_router(health_router, prefix="/api/{service}", tags=["Health"])
app.include_router({service}_router, prefix="/api/{service}", tags=["{to_title(service)}"])
"""

    def _svc_worker(self, service: str) -> str:
        return f"""from celery import Celery
from app.core.config import settings

app = Celery(
    "{service}_service",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)


@app.task
def example_task(payload: dict) -> dict:
    \"\"\"Example Celery task. Replace with real business logic.\"\"\"
    return {{"processed": True, "payload": payload}}
"""

    def _svc_config(self, service: str) -> str:
        return f"""from typing import List, Any
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_ENV: str = "development"
    APP_NAME: str = "{to_title(service)} Service"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    SECRET_KEY: str = "unsafe-secret-key-change-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/{service}_db"
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10

    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    CORS_ORIGINS: Any = ["http://localhost:3000"]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: Any) -> Any:
        if isinstance(v, str):
            if v.startswith("[") and v.endswith("]"):
                import json
                return json.loads(v)
            return [x.strip() for x in v.split(",") if x.strip()]
        return v


settings = Settings()
"""

    def _svc_security(self) -> str:
        return """from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from jose import JWTError, jwt
from passlib.context import CryptContext
from app.core.config import settings

ALGORITHM = "HS256"
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def create_access_token(subject: Any, expires_delta: Optional[timedelta] = None) -> str:
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    return jwt.encode({"exp": expire, "sub": str(subject), "type": "access"}, settings.SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return {}
"""

    def _svc_dependencies(self) -> str:
        return """from typing import AsyncGenerator, Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import AsyncSessionLocal
from app.core.security import decode_token

bearer_scheme = HTTPBearer(auto_error=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_current_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> int:
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_token(credentials.credentials)
    if not payload or payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")
    return int(user_id)
"""

    def _svc_db_session(self) -> str:
        return """from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from app.core.config import settings

engine = create_async_engine(
    settings.DATABASE_URL,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    echo=settings.DEBUG,
    future=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)
"""

    def _svc_db_base(self) -> str:
        return """from sqlalchemy import Column, DateTime, func
from sqlalchemy.orm import DeclarativeBase, declared_attr


class Base(DeclarativeBase):
    @declared_attr.directive
    def __tablename__(cls) -> str:
        return cls.__name__.lower() + "s"


class TimestampMixin:
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
"""

    def _svc_model(self, service: str, pascal: str) -> str:
        return f"""from sqlalchemy import Boolean, Column, Integer, String, Text
from app.db.base import Base, TimestampMixin


class {pascal}(Base, TimestampMixin):
    __tablename__ = "{service}s"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=False, default="")
    is_active = Column(Boolean, nullable=False, default=True, index=True)

    def __repr__(self) -> str:
        return f"<{pascal}(id={{self.id}}, name={{self.name!r}})>"
"""

    def _svc_schema(self, service: str, pascal: str) -> str:
        return f"""from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class {pascal}Base(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    description: str = Field(default="", max_length=5000)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        return v.strip()


class {pascal}Create({pascal}Base):
    pass


class {pascal}Update(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=255)
    description: Optional[str] = Field(None, max_length=5000)
    is_active: Optional[bool] = None


class {pascal}Response({pascal}Base):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {{"from_attributes": True}}
"""

    def _svc_repository(self, service: str, pascal: str) -> str:
        return f"""from typing import List, Optional, Tuple
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.domain.model import {pascal}


class {pascal}Repository:

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(self, pk: int) -> Optional[{pascal}]:
        result = await self.db.execute(select({pascal}).where({pascal}.id == pk))
        return result.scalar_one_or_none()

    async def get_all(self, skip: int = 0, limit: int = 20, active_only: bool = True) -> Tuple[List[{pascal}], int]:
        query = select({pascal})
        count_query = select(func.count()).select_from({pascal})
        if active_only:
            query = query.where({pascal}.is_active.is_(True))
            count_query = count_query.where({pascal}.is_active.is_(True))
        total = (await self.db.execute(count_query)).scalar_one()
        items = list((await self.db.execute(query.offset(skip).limit(limit).order_by({pascal}.id.desc()))).scalars().all())
        return items, total

    async def create(self, name: str, description: str = "") -> {pascal}:
        instance = {pascal}(name=name, description=description)
        self.db.add(instance)
        await self.db.flush()
        await self.db.refresh(instance)
        return instance

    async def update(self, instance: {pascal}, **kwargs) -> {pascal}:
        for k, v in kwargs.items():
            if v is not None:
                setattr(instance, k, v)
        await self.db.flush()
        await self.db.refresh(instance)
        return instance

    async def delete(self, instance: {pascal}) -> None:
        await self.db.delete(instance)
        await self.db.flush()
"""

    def _svc_service(self, service: str, pascal: str) -> str:
        return f"""import logging
from typing import List, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.domain.model import {pascal}
from app.domain.repository import {pascal}Repository
from app.domain.schema import {pascal}Create, {pascal}Update
from app.common.exceptions import NotFoundException

logger = logging.getLogger(__name__)


class {pascal}Service:

    def __init__(self, db: AsyncSession):
        self.repo = {pascal}Repository(db)

    async def list(self, page: int = 1, page_size: int = 20) -> Tuple[List[{pascal}], int]:
        skip = (page - 1) * page_size
        return await self.repo.get_all(skip=skip, limit=page_size)

    async def get(self, pk: int) -> {pascal}:
        instance = await self.repo.get_by_id(pk)
        if not instance:
            raise NotFoundException("{pascal}", pk)
        return instance

    async def create(self, data: {pascal}Create) -> {pascal}:
        instance = await self.repo.create(name=data.name, description=data.description)
        logger.info("{pascal} created: id=%s", instance.id)
        return instance

    async def update(self, pk: int, data: {pascal}Update) -> {pascal}:
        instance = await self.get(pk)
        updated = await self.repo.update(instance, name=data.name, description=data.description, is_active=data.is_active)
        logger.info("{pascal} updated: id=%s", updated.id)
        return updated

    async def delete(self, pk: int) -> None:
        instance = await self.get(pk)
        await self.repo.delete(instance)
        logger.info("{pascal} deleted: id=%s", pk)
"""

    def _svc_routes(self, service: str, pascal: str) -> str:
        return f"""import math
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.dependencies import get_db, get_current_user_id
from app.domain.schema import {pascal}Create, {pascal}Update, {pascal}Response
from app.domain.service import {pascal}Service

router = APIRouter()


@router.get("", summary="List {to_title(service)}s")
async def list_{service}s(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: int = Depends(get_current_user_id),
):
    svc = {pascal}Service(db)
    items, total = await svc.list(page=page, page_size=page_size)
    total_pages = math.ceil(total / page_size) if page_size > 0 else 0
    return {{
        "success": True,
        "pagination": {{
            "count": total,
            "total_pages": total_pages,
            "current_page": page,
            "page_size": page_size,
        }},
        "results": [{pascal}Response.model_validate(i) for i in items],
    }}


@router.post("", response_model={pascal}Response, status_code=status.HTTP_201_CREATED, summary="Create {to_title(service)}")
async def create_{service}(
    data: {pascal}Create,
    db: AsyncSession = Depends(get_db),
    _: int = Depends(get_current_user_id),
):
    return await {pascal}Service(db).create(data)


@router.get("/{{pk}}", response_model={pascal}Response, summary="Get {to_title(service)}")
async def get_{service}(
    pk: int,
    db: AsyncSession = Depends(get_db),
    _: int = Depends(get_current_user_id),
):
    return await {pascal}Service(db).get(pk)


@router.put("/{{pk}}", response_model={pascal}Response, summary="Update {to_title(service)}")
async def update_{service}(
    pk: int,
    data: {pascal}Update,
    db: AsyncSession = Depends(get_db),
    _: int = Depends(get_current_user_id),
):
    return await {pascal}Service(db).update(pk, data)


@router.delete("/{{pk}}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete {to_title(service)}")
async def delete_{service}(
    pk: int,
    db: AsyncSession = Depends(get_db),
    _: int = Depends(get_current_user_id),
):
    await {pascal}Service(db).delete(pk)
"""

    def _svc_exceptions(self) -> str:
        return """import logging
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

logger = logging.getLogger(__name__)


class AppException(Exception):
    def __init__(self, message: str, code: str = "error", status_code: int = 400):
        self.message = message
        self.code = code
        self.status_code = status_code
        super().__init__(message)


class NotFoundException(AppException):
    def __init__(self, resource: str = "Resource", resource_id: int = 0):
        super().__init__(
            message=f"{resource} with id {resource_id} not found.",
            code="not_found",
            status_code=404,
        )


class ConflictException(AppException):
    def __init__(self, message: str = "Resource already exists."):
        super().__init__(message=message, code="conflict", status_code=409)


def setup_exception_handlers(app: FastAPI) -> None:

    @app.exception_handler(AppException)
    async def app_exc_handler(request: Request, exc: AppException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"success": False, "error": {"code": exc.code, "message": exc.message, "details": {}}},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = {}
        for e in exc.errors():
            field = ".".join(str(l) for l in e["loc"] if l != "body")
            details[field] = e["msg"]
        return JSONResponse(
            status_code=422,
            content={"success": False, "error": {"code": "validation_error", "message": "Validation failed.", "details": details}},
        )

    @app.exception_handler(Exception)
    async def generic_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": {"code": "internal_server_error", "message": "An unexpected error occurred.", "details": {}}},
        )
"""

    def _svc_health(self) -> str:
        return """import time
from fastapi import APIRouter
from sqlalchemy import text
from app.db.session import AsyncSessionLocal

router = APIRouter()


@router.get("/health")
async def health_check():
    checks = {}
    overall = "healthy"
    try:
        start = time.monotonic()
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = {"status": "healthy", "response_time_ms": round((time.monotonic() - start) * 1000, 2)}
    except Exception as e:
        checks["database"] = {"status": "unhealthy", "error": str(e)}
        overall = "unhealthy"
    return {"status": overall, "checks": checks}
"""

    def _svc_middleware(self) -> str:
        return """import logging
import time
import uuid
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger(__name__)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        start = time.monotonic()
        response = await call_next(request)
        duration_ms = round((time.monotonic() - start) * 1000, 2)
        logger.info("%s %s %s %.2fms", request.method, request.url.path, response.status_code, duration_ms)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time"] = f"{duration_ms}ms"
        return response
"""

    def _svc_pagination(self) -> str:
        return """from typing import Generic, List, TypeVar
from pydantic import BaseModel

T = TypeVar("T")


class PaginationParams(BaseModel):
    page: int = 1
    page_size: int = 20

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class Page(BaseModel, Generic[T]):
    success: bool = True
    pagination: dict
    results: List[T]
"""

    def _alembic_env(self, service: str, pascal: str) -> str:
        return f"""import asyncio
from logging.config import fileConfig
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config
from alembic import context
from app.db.base import Base
from app.core.config import settings
from app.domain.model import {pascal}  # noqa: F401 — ensure model is registered

config = context.config
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True, dialect_opts={{"paramstyle": "named"}})
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {{}}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
"""

    def _alembic_mako(self) -> str:
        return """\"\"\"${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date}

\"\"\"
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
${imports if imports else ""}

revision: str = ${repr(up_revision)}
down_revision: Union[str, None] = ${repr(down_revision)}
branch_labels: Union[str, Sequence[str], None] = ${repr(branch_labels)}
depends_on: Union[str, Sequence[str], None] = ${repr(depends_on)}


def upgrade() -> None:
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
    ${downgrades if downgrades else "pass"}
"""

    def _svc_entrypoint(self, service: str) -> str:
        return f"""#!/bin/bash
set -e

if [ $# -eq 0 ] || [ "${{1#-}}" != "$1" ]; then
    set -- uvicorn app.main:app \\
        --host 0.0.0.0 \\
        --port 8000 \\
        --workers 4 \\
        --loop uvloop \\
        --access-log \\
        --log-level info "$@"
fi

if [ "$1" = "uvicorn" ]; then
    echo "Running Alembic migrations for {service} service..."
    alembic upgrade head
    echo "Creating database tables for {service} service..."
    python -c "
import asyncio
async def init_db():
    from app.db.session import engine
    from app.db.base import Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()
asyncio.run(init_db())
"
fi

exec "$@"
"""

    def _svc_test_routes(self, service: str, pascal: str) -> str:
        return f"""import pytest
from httpx import AsyncClient
from app.main import app


@pytest.fixture
async def client():
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac


class Test{pascal}Routes:

    async def test_health_check(self, client: AsyncClient):
        response = await client.get("/api/{service}/health")
        assert response.status_code == 200
        assert response.json()["status"] in ("healthy", "degraded", "unhealthy")

    async def test_list_{service}s_unauthenticated(self, client: AsyncClient):
        response = await client.get("/api/{service}/")
        assert response.status_code == 401

    async def test_create_{service}_unauthenticated(self, client: AsyncClient):
        response = await client.post("/api/{service}/", json={{"name": "test", "description": "desc"}})
        assert response.status_code == 401
"""

    def _svc_test_service(self, service: str, pascal: str) -> str:
        return f"""import pytest
from unittest.mock import AsyncMock, MagicMock
from app.domain.service import {pascal}Service
from app.domain.schema import {pascal}Create, {pascal}Update
from app.common.exceptions import NotFoundException


class Test{pascal}Service:

    @pytest.fixture
    def mock_db(self):
        return AsyncMock()

    @pytest.fixture
    def service(self, mock_db):
        return {pascal}Service(mock_db)

    async def test_get_not_found(self, service: {pascal}Service):
        service.repo.get_by_id = AsyncMock(return_value=None)
        with pytest.raises(NotFoundException):
            await service.get(999)

    async def test_create(self, service: {pascal}Service):
        mock_instance = MagicMock()
        mock_instance.id = 1
        mock_instance.name = "Test"
        service.repo.create = AsyncMock(return_value=mock_instance)
        data = {pascal}Create(name="Test", description="")
        result = await service.create(data)
        assert result.name == "Test"
"""
