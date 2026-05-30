import os
from typing import List
from backend_cli.generators import BaseGenerator
from backend_cli.utils.file_writer import write_file, make_dir, write_empty_init
from backend_cli.utils.naming import to_pascal_case, to_title
from backend_cli.exceptions import GeneratorError


class FastAPIGenerator(BaseGenerator):
    def __init__(self, project_name: str, apps: List[str]):
        super().__init__(project_name, apps)
        self.root = project_name

    def generate(self) -> None:
        try:
            self._create_root_files()
            self._create_app_package()
            self._create_modules()
            self._create_alembic()
        except OSError as e:
            raise GeneratorError(f"File system error: {e}") from e

    # ------------------------------------------------------------------
    # Root-level files
    # ------------------------------------------------------------------

    def _create_root_files(self) -> None:
        r = self.root
        write_file(f"{r}/requirements.txt", self._requirements_txt())
        write_file(f"{r}/Dockerfile", self._dockerfile())
        write_file(f"{r}/docker-compose.yml", self._docker_compose())
        write_file(f"{r}/.env.example", self._env_example())
        write_file(f"{r}/.gitignore", self._gitignore())
        write_file(f"{r}/Makefile", self._makefile())
        write_file(f"{r}/pyproject.toml", self._pyproject_toml())
        write_file(f"{r}/README.md", self._readme())

    def _requirements_txt(self) -> str:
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
mypy>=1.5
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
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/health"]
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
    command: celery -A app.worker worker -l info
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
        return f"""APP_ENV=development
APP_NAME={to_title(p)} API
APP_VERSION=1.0.0
SECRET_KEY=change-me-in-production-use-long-random-string
DEBUG=true
ALLOWED_HOSTS=localhost,127.0.0.1

DATABASE_URL=postgresql+asyncpg://postgres:postgres@postgres:5432/{p}_db
DB_POOL_SIZE=5
DB_MAX_OVERFLOW=10

REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/1
CELERY_RESULT_BACKEND=redis://redis:6379/2

ACCESS_TOKEN_EXPIRE_MINUTES=60
REFRESH_TOKEN_EXPIRE_DAYS=7

CORS_ORIGINS=http://localhost:3000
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

    def _makefile(self) -> str:
        return """.PHONY: run migrate revision test lint format docker-up docker-down

run:
\tuvicorn app.main:app --reload --host 0.0.0.0 --port 8000

migrate:
\talembic upgrade head

revision:
\talembic revision --autogenerate -m "$(msg)"

test:
\tpython -m pytest

test-cov:
\tpython -m pytest --cov=app --cov-report=html

lint:
\tmypy app/

format:
\tblack app/ && isort app/

docker-up:
\tdocker compose up --build

docker-down:
\tdocker compose down -v
"""

    def _pyproject_toml(self) -> str:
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

[tool.mypy]
python_version = "3.11"
ignore_missing_imports = true
strict = true
"""

    def _readme(self) -> str:
        p = self.project_name
        title = to_title(p)
        modules_list = "\n".join(f"- `{a}`" for a in self.apps)
        return f"""# {title}

A production-ready FastAPI project.

## Modules

{modules_list}

## Quick Start

```bash
cp .env.example .env
docker compose up --build
```

API docs: http://localhost:8000/docs
ReDoc: http://localhost:8000/redoc

## Development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

## Testing

```bash
make test
make test-cov
```
"""

    # ------------------------------------------------------------------
    # App package
    # ------------------------------------------------------------------

    def _create_app_package(self) -> None:
        r = self.root
        app_dir = f"{r}/app"
        write_empty_init(app_dir)
        write_file(f"{app_dir}/main.py", self._main_py())
        write_file(f"{app_dir}/worker.py", self._worker_py())

        # core/
        core = f"{app_dir}/core"
        write_empty_init(core)
        write_file(f"{core}/config.py", self._core_config())
        write_file(f"{core}/security.py", self._core_security())
        write_file(f"{core}/dependencies.py", self._core_dependencies())

        # db/
        db = f"{app_dir}/db"
        write_empty_init(db)
        write_file(f"{db}/session.py", self._db_session())
        write_file(f"{db}/base.py", self._db_base())

        # common/
        common = f"{app_dir}/common"
        write_empty_init(common)
        write_file(f"{common}/exceptions.py", self._common_exceptions())
        write_file(f"{common}/responses.py", self._common_responses())
        write_file(f"{common}/pagination.py", self._common_pagination())
        write_file(f"{common}/health.py", self._common_health())
        write_file(f"{common}/middleware.py", self._common_middleware())

        # scripts/
        scripts = f"{r}/scripts"
        make_dir(scripts)
        write_file(f"{scripts}/entrypoint.sh", self._entrypoint_sh())

    def _main_py(self) -> str:
        p = self.project_name
        router_imports = "\n".join(
            f"from app.modules.{a}.routes import router as {a}_router"
            for a in self.apps
        )
        router_includes = "\n".join(
            f'app.include_router({a}_router, prefix="/api/{a}", tags=["{to_title(a)}"])'
            for a in self.apps
        )
        return f"""from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.common.exceptions import setup_exception_handlers
from app.common.middleware import RequestLoggingMiddleware
from app.common.health import router as health_router
from app.db.session import engine
from app.db.base import Base

{router_imports}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception as e:
        import logging
        logging.getLogger("uvicorn.error").warning(f"Database initialization warning: {{e}}")
    yield
    # Shutdown
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Production-ready API built with FastAPI.",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

# Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["*"])
app.add_middleware(RequestLoggingMiddleware)

# Exception handlers
setup_exception_handlers(app)

# Routers
app.include_router(health_router, prefix="/api", tags=["Health"])
{router_includes}
"""

    def _worker_py(self) -> str:
        p = self.project_name
        return f"""from celery import Celery
from app.core.config import settings

app = Celery(
    "{p}",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        # Add task module paths here
        # "app.modules.users.tasks",
    ],
)

app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)
"""

    def _core_config(self) -> str:
        return """from typing import List, Any
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import AnyUrl, field_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_ENV: str = "development"
    APP_NAME: str = "FastAPI App"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    SECRET_KEY: str = "unsafe-secret-key-change-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/app_db"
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

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def is_development(self) -> bool:
        return self.APP_ENV == "development"


settings = Settings()
"""

    def _core_security(self) -> str:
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
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        )
    to_encode = {"exp": expire, "sub": str(subject), "type": "access"}
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(subject: Any) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode = {"exp": expire, "sub": str(subject), "type": "refresh"}
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        return {}
"""

    def _core_dependencies(self) -> str:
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
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
        )
    return int(user_id)
"""

    def _db_session(self) -> str:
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

    def _db_base(self) -> str:
        return """from sqlalchemy import Column, DateTime, Integer, func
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

    def _common_exceptions(self) -> str:
        return """import logging
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

logger = logging.getLogger(__name__)


class AppException(Exception):
    def __init__(
        self,
        message: str,
        code: str = "app_error",
        status_code: int = status.HTTP_400_BAD_REQUEST,
    ):
        self.message = message
        self.code = code
        self.status_code = status_code
        super().__init__(message)


class NotFoundException(AppException):
    def __init__(self, resource: str = "Resource", resource_id: int = 0):
        super().__init__(
            message=f"{resource} with id {resource_id} not found.",
            code="not_found",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class ConflictException(AppException):
    def __init__(self, message: str = "Resource already exists."):
        super().__init__(message=message, code="conflict", status_code=status.HTTP_409_CONFLICT)


class ForbiddenException(AppException):
    def __init__(self, message: str = "You do not have permission to perform this action."):
        super().__init__(message=message, code="forbidden", status_code=status.HTTP_403_FORBIDDEN)


def setup_exception_handlers(app: FastAPI) -> None:

    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "error": {"code": exc.code, "message": exc.message, "details": {}},
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = {}
        for error in exc.errors():
            field = ".".join(str(loc) for loc in error["loc"] if loc != "body")
            details[field] = error["msg"]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "success": False,
                "error": {
                    "code": "validation_error",
                    "message": "Validation failed. Please check the submitted data.",
                    "details": details,
                },
            },
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "success": False,
                "error": {
                    "code": "integrity_error",
                    "message": "A resource with this data already exists.",
                    "details": {},
                },
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "error": {
                    "code": "internal_server_error",
                    "message": "An unexpected error occurred.",
                    "details": {},
                },
            },
        )
"""

    def _common_responses(self) -> str:
        return """from typing import Any, Generic, List, Optional, TypeVar
from pydantic import BaseModel

T = TypeVar("T")


class SuccessResponse(BaseModel, Generic[T]):
    success: bool = True
    message: str = "Success"
    data: Optional[T] = None


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict = {}


class ErrorResponse(BaseModel):
    success: bool = False
    error: ErrorDetail


class PaginatedResponse(BaseModel, Generic[T]):
    success: bool = True
    pagination: dict
    results: List[T]


def ok(data: Any = None, message: str = "Success") -> dict:
    payload: dict = {"success": True, "message": message}
    if data is not None:
        payload["data"] = data
    return payload


def created(data: Any, message: str = "Created successfully") -> dict:
    return {"success": True, "message": message, "data": data}
"""

    def _common_pagination(self) -> str:
        return """from typing import Generic, List, TypeVar
from pydantic import BaseModel

T = TypeVar("T")


class PaginationParams(BaseModel):
    page: int = 1
    page_size: int = 20

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        return self.page_size


class Page(BaseModel, Generic[T]):
    success: bool = True
    pagination: dict
    results: List[T]

    @classmethod
    def create(cls, items: List[T], total: int, params: PaginationParams) -> "Page[T]":
        import math
        total_pages = math.ceil(total / params.page_size) if params.page_size > 0 else 0
        return cls(
            pagination={
                "count": total,
                "total_pages": total_pages,
                "current_page": params.page,
                "page_size": params.page_size,
            },
            results=items,
        )
"""

    def _common_health(self) -> str:
        return """import time
from fastapi import APIRouter
from sqlalchemy import text
from app.db.session import AsyncSessionLocal

router = APIRouter()


@router.get("/health", tags=["Health"])
async def health_check():
    checks = {}
    overall_status = "healthy"

    # Database check
    try:
        start = time.monotonic()
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = {
            "status": "healthy",
            "response_time_ms": round((time.monotonic() - start) * 1000, 2),
        }
    except Exception as e:
        checks["database"] = {"status": "unhealthy", "error": str(e)}
        overall_status = "unhealthy"

    return {"status": overall_status, "checks": checks}
"""

    def _common_middleware(self) -> str:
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
        logger.info(
            "%s %s %s %s %.2fms",
            request.method,
            request.url.path,
            response.status_code,
            request_id,
            duration_ms,
        )

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time"] = f"{duration_ms}ms"
        return response
"""

    def _entrypoint_sh(self) -> str:
        return """#!/bin/bash
set -e

if [ $# -eq 0 ] || [ "${1#-}" != "$1" ]; then
    set -- uvicorn app.main:app \\
        --host 0.0.0.0 \\
        --port 8000 \\
        --workers 4 \\
        --loop uvloop \\
        --access-log \\
        --log-level info "$@"
fi

if [ "$1" = "uvicorn" ]; then
    echo "Running Alembic migrations..."
    alembic upgrade head
    echo "Creating database tables..."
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

    # ------------------------------------------------------------------
    # Modules (one per app)
    # ------------------------------------------------------------------

    def _create_modules(self) -> None:
        for app in self.apps:
            self._create_module(app)

    def _create_module(self, app: str) -> None:
        r = self.root
        pascal = to_pascal_case(app)
        mod_dir = f"{r}/app/modules/{app}"
        write_empty_init(f"{r}/app/modules")
        write_empty_init(mod_dir)
        write_file(f"{mod_dir}/model.py", self._module_model(app, pascal))
        write_file(f"{mod_dir}/schema.py", self._module_schema(app, pascal))
        write_file(f"{mod_dir}/repository.py", self._module_repository(app, pascal))
        write_file(f"{mod_dir}/service.py", self._module_service(app, pascal))
        write_file(f"{mod_dir}/routes.py", self._module_routes(app, pascal))
        # tests
        tests_dir = f"{mod_dir}/tests"
        write_empty_init(tests_dir)
        write_file(f"{tests_dir}/test_routes.py", self._module_test_routes(app, pascal))
        write_file(f"{tests_dir}/test_service.py", self._module_test_service(app, pascal))

    def _module_model(self, app: str, pascal: str) -> str:
        return f"""from sqlalchemy import Boolean, Column, Integer, String, Text
from app.db.base import Base, TimestampMixin


class {pascal}(Base, TimestampMixin):
    __tablename__ = "{app}s"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=False, default="")
    is_active = Column(Boolean, nullable=False, default=True, index=True)

    def __repr__(self) -> str:
        return f"<{pascal}(id={{self.id}}, name={{self.name!r}})>"
"""

    def _module_schema(self, app: str, pascal: str) -> str:
        return f"""from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class {pascal}Base(BaseModel):
    name: str = Field(..., min_length=2, max_length=255, description="Name of the {app}")
    description: str = Field(default="", max_length=5000, description="Description")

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


class {pascal}ListResponse(BaseModel):
    success: bool = True
    pagination: dict
    results: list[{pascal}Response]
"""

    def _module_repository(self, app: str, pascal: str) -> str:
        return f"""from typing import List, Optional, Tuple
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.{app}.model import {pascal}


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
        total_result = await self.db.execute(count_query)
        total = total_result.scalar_one()
        result = await self.db.execute(query.offset(skip).limit(limit).order_by({pascal}.id.desc()))
        items = list(result.scalars().all())
        return items, total

    async def create(self, name: str, description: str = "") -> {pascal}:
        instance = {pascal}(name=name, description=description)
        self.db.add(instance)
        await self.db.flush()
        await self.db.refresh(instance)
        return instance

    async def update(self, instance: {pascal}, **kwargs) -> {pascal}:
        for field, value in kwargs.items():
            if value is not None:
                setattr(instance, field, value)
        await self.db.flush()
        await self.db.refresh(instance)
        return instance

    async def delete(self, instance: {pascal}) -> None:
        await self.db.delete(instance)
        await self.db.flush()

    async def search(self, query: str) -> List[{pascal}]:
        result = await self.db.execute(
            select({pascal}).where(
                {pascal}.name.ilike(f"%{{query}}%")
                | {pascal}.description.ilike(f"%{{query}}%")
            )
        )
        return list(result.scalars().all())
"""

    def _module_service(self, app: str, pascal: str) -> str:
        return f"""import logging
from typing import List, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.{app}.model import {pascal}
from app.modules.{app}.repository import {pascal}Repository
from app.modules.{app}.schema import {pascal}Create, {pascal}Update
from app.common.exceptions import NotFoundException

logger = logging.getLogger(__name__)


class {pascal}Service:

    def __init__(self, db: AsyncSession):
        self.repo = {pascal}Repository(db)

    async def list(
        self,
        page: int = 1,
        page_size: int = 20,
        active_only: bool = True,
    ) -> Tuple[List[{pascal}], int]:
        skip = (page - 1) * page_size
        return await self.repo.get_all(skip=skip, limit=page_size, active_only=active_only)

    async def get(self, pk: int) -> {pascal}:
        instance = await self.repo.get_by_id(pk)
        if not instance:
            raise NotFoundException("{pascal}", pk)
        return instance

    async def create(self, data: {pascal}Create) -> {pascal}:
        instance = await self.repo.create(name=data.name, description=data.description)
        logger.info("{pascal} created: id=%s name=%s", instance.id, instance.name)
        return instance

    async def update(self, pk: int, data: {pascal}Update) -> {pascal}:
        instance = await self.get(pk)
        updated = await self.repo.update(
            instance,
            name=data.name,
            description=data.description,
            is_active=data.is_active,
        )
        logger.info("{pascal} updated: id=%s", updated.id)
        return updated

    async def delete(self, pk: int) -> None:
        instance = await self.get(pk)
        await self.repo.delete(instance)
        logger.info("{pascal} deleted: id=%s", pk)

    async def search(self, query: str) -> List[{pascal}]:
        return await self.repo.search(query)
"""

    def _module_routes(self, app: str, pascal: str) -> str:
        return f"""import math
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.dependencies import get_db, get_current_user_id
from app.modules.{app}.schema import (
    {pascal}Create,
    {pascal}Update,
    {pascal}Response,
    {pascal}ListResponse,
)
from app.modules.{app}.service import {pascal}Service

router = APIRouter()


@router.get("", response_model={pascal}ListResponse, summary="List {to_title(app)}s")
async def list_{app}s(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=200, description="Items per page"),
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
        "results": items,
    }}


@router.post("", response_model={pascal}Response, status_code=status.HTTP_201_CREATED, summary="Create {to_title(app)}")
async def create_{app}(
    data: {pascal}Create,
    db: AsyncSession = Depends(get_db),
    _: int = Depends(get_current_user_id),
):
    svc = {pascal}Service(db)
    return await svc.create(data)


@router.get("/search", response_model=list[{pascal}Response], summary="Search {to_title(app)}s")
async def search_{app}s(
    q: str = Query(..., min_length=1, description="Search query"),
    db: AsyncSession = Depends(get_db),
    _: int = Depends(get_current_user_id),
):
    svc = {pascal}Service(db)
    return await svc.search(q)


@router.get("/{{pk}}", response_model={pascal}Response, summary="Get {to_title(app)}")
async def get_{app}(
    pk: int,
    db: AsyncSession = Depends(get_db),
    _: int = Depends(get_current_user_id),
):
    svc = {pascal}Service(db)
    return await svc.get(pk)


@router.put("/{{pk}}", response_model={pascal}Response, summary="Update {to_title(app)}")
async def update_{app}(
    pk: int,
    data: {pascal}Update,
    db: AsyncSession = Depends(get_db),
    _: int = Depends(get_current_user_id),
):
    svc = {pascal}Service(db)
    return await svc.update(pk, data)


@router.delete("/{{pk}}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete {to_title(app)}")
async def delete_{app}(
    pk: int,
    db: AsyncSession = Depends(get_db),
    _: int = Depends(get_current_user_id),
):
    svc = {pascal}Service(db)
    await svc.delete(pk)
"""

    def _module_test_routes(self, app: str, pascal: str) -> str:
        return f"""import pytest
from httpx import AsyncClient
from app.main import app


@pytest.fixture
async def client():
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac


class Test{pascal}Routes:

    async def test_list_{app}s_unauthenticated(self, client: AsyncClient):
        response = await client.get("/api/{app}/")
        assert response.status_code == 401

    async def test_health_check(self, client: AsyncClient):
        response = await client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["status"] in ("healthy", "degraded")
"""

    def _module_test_service(self, app: str, pascal: str) -> str:
        return f"""import pytest
from unittest.mock import AsyncMock, MagicMock
from app.modules.{app}.service import {pascal}Service
from app.modules.{app}.schema import {pascal}Create, {pascal}Update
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
        data = {pascal}Create(name="Test", description="desc")
        result = await service.create(data)
        assert result.name == "Test"
        service.repo.create.assert_called_once_with(name="Test", description="desc")
"""

    # ------------------------------------------------------------------
    # Alembic
    # ------------------------------------------------------------------

    def _create_alembic(self) -> None:
        r = self.root
        alembic_dir = f"{r}/alembic"
        make_dir(f"{alembic_dir}/versions")
        write_file(f"{alembic_dir}/versions/.gitkeep", "")
        write_file(f"{r}/alembic.ini", self._alembic_ini())
        write_file(f"{alembic_dir}/env.py", self._alembic_env())
        write_file(f"{alembic_dir}/script.py.mako", self._alembic_mako())

    def _alembic_ini(self) -> str:
        p = self.project_name
        return f"""[alembic]
script_location = alembic
prepend_sys_path = .
version_path_separator = os
sqlalchemy.url = postgresql+asyncpg://postgres:postgres@localhost:5432/{p}_db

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

    def _alembic_env(self) -> str:
        module_imports = "\n".join(
            f"from app.modules.{a}.model import {to_pascal_case(a)}  # noqa: F401"
            for a in self.apps
        )
        return f"""import asyncio
from logging.config import fileConfig
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config
from alembic import context
from app.db.base import Base
from app.core.config import settings

# Import all models so Alembic can detect them
{module_imports}

config = context.config
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={{"paramstyle": "named"}},
    )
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
