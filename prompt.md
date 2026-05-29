You are a senior backend architect and CLI scaffolding engineer.

Build a production-ready backend CLI tool.

The CLI must work with ONE command only. It must not ask interactive questions. Everything should be passed in the command.

The CLI should support this command pattern:

backend-cli start <framework> <project_name> <apps_or_services...>

Examples:

backend-cli start drf hotel_project users bookings payments
backend-cli start fastapi hotel_project users bookings payments
backend-cli start drf hotel_project users
backend-cli start fastapi hotel_project users
backend-cli start drf-microservices hotel_system customer booking payment notification
backend-cli start fastapi-microservices hotel_system customer booking payment notification

Meaning:

1. If framework is `drf`, create one Django REST Framework monolith project.
2. If framework is `fastapi`, create one FastAPI monolith project.
3. If framework is `drf-microservices`, create multiple Django REST Framework microservices.
4. If framework is `fastapi-microservices`, create multiple FastAPI microservices.
5. If one app/service name is given, create one app/service.
6. If many app/service names are given, create all of them.
7. No interactive prompts.
8. No missing folders.
9. No placeholder-only project.
10. The generated project should look like a real production backend project.

The CLI must automatically include:

- Dockerfile
- docker-compose.yml
- PostgreSQL config
- Redis config
- Celery or background worker config where applicable
- `.env.example`
- `.gitignore`
- README.md
- health check endpoint
- logger setup
- middleware setup
- exception handling
- API versioning
- database config
- settings/config module
- tests folder
- Makefile
- requirements.txt or pyproject.toml
- linting/formatting config
- OpenAPI/API docs config
- modular folder structure
- service layer
- repository/selectors layer
- separate models folder
- separate serializers/schemas folder
- separate views/routes folder
- separate urls/router folder
- separate permissions/dependencies folder
- separate middleware folder
- separate common/shared folder

The CLI should be built in Python using Typer.

The CLI project itself should have this structure:

backend_cli/
├── pyproject.toml
├── README.md
├── backend_cli/
│   ├── __init__.py
│   ├── main.py
│   ├── commands/
│   │   ├── __init__.py
│   │   └── start.py
│   ├── generators/
│   │   ├── __init__.py
│   │   ├── drf_generator.py
│   │   ├── fastapi_generator.py
│   │   ├── drf_microservices_generator.py
│   │   └── fastapi_microservices_generator.py
│   ├── templates/
│   │   ├── drf/
│   │   ├── fastapi/
│   │   ├── drf_microservice/
│   │   └── fastapi_microservice/
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── naming.py
│   │   ├── file_writer.py
│   │   └── validators.py
│   └── exceptions.py
└── tests/

The command should validate names:

- project_name must be snake_case compatible
- app/service names must be snake_case compatible
- duplicate app/service names should fail
- reserved Python/Django/FastAPI names should fail
- invalid names should show a clear error

Command behavior:

backend-cli start drf hotel_project users bookings

Should generate:

hotel_project/
├── manage.py
├── README.md
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── .gitignore
├── Makefile
├── requirements.txt
├── pyproject.toml
├── hotel_project/
│   ├── __init__.py
│   ├── asgi.py
│   ├── wsgi.py
│   ├── urls.py
│   ├── celery.py
│   └── settings/
│       ├── __init__.py
│       ├── base.py
│       ├── dev.py
│       ├── prod.py
│       └── test.py
├── apps/
│   ├── users/
│   │   ├── __init__.py
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── urls.py
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   └── user.py
│   │   ├── serializers/
│   │   │   ├── __init__.py
│   │   │   └── user_serializer.py
│   │   ├── views/
│   │   │   ├── __init__.py
│   │   │   └── user_view.py
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   └── user_service.py
│   │   ├── selectors/
│   │   │   ├── __init__.py
│   │   │   └── user_selector.py
│   │   ├── permissions/
│   │   │   ├── __init__.py
│   │   │   └── user_permission.py
│   │   ├── filters/
│   │   │   ├── __init__.py
│   │   │   └── user_filter.py
│   │   ├── tasks/
│   │   │   ├── __init__.py
│   │   │   └── user_tasks.py
│   │   ├── migrations/
│   │   │   └── __init__.py
│   │   └── tests/
│   │       ├── __init__.py
│   │       ├── test_models.py
│   │       ├── test_views.py
│   │       └── test_services.py
│   └── bookings/
│       └── same structure as users
├── common/
│   ├── __init__.py
│   ├── exceptions.py
│   ├── middleware.py
│   ├── pagination.py
│   ├── permissions.py
│   ├── responses.py
│   ├── logging.py
│   ├── health.py
│   └── utils.py
└── scripts/
    ├── wait_for_db.py
    └── entrypoint.sh

For Django DRF generation rules:

- Use Django REST Framework.
- Use PostgreSQL by default.
- Use Redis by default.
- Use Celery by default.
- Use django-environ for environment variables.
- Use drf-spectacular for OpenAPI docs.
- Use JWT-ready auth config but do not force user model unless app name is users.
- Use split settings: base, dev, prod, test.
- Add health check endpoint at `/api/v1/health/`.
- Add API docs at `/api/docs/` and schema at `/api/schema/`.
- Add global exception handler.
- Add request logging middleware.
- Add structured logger config.
- Add standard API response helper.
- Add pagination class.
- Add default permissions.
- Add app-level urls.py for every app.
- Include every generated app in INSTALLED_APPS.
- Include every app URL inside project urls.py.
- Generate each app with folders, not single flat files.
- Business logic must go inside services.
- Read/query logic must go inside selectors.
- Views must only handle request/response.
- Serializers must only validate and serialize data.
- Models must be inside models/ folder.
- Serializers must be inside serializers/ folder.
- Views must be inside views/ folder.

Command behavior:

backend-cli start fastapi hotel_project users bookings

Should generate:

hotel_project/
├── README.md
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── .gitignore
├── Makefile
├── requirements.txt
├── pyproject.toml
├── alembic.ini
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── api/
│   │   ├── __init__.py
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── router.py
│   │       └── endpoints/
│   │           ├── __init__.py
│   │           ├── health.py
│   │           ├── users.py
│   │           └── bookings.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── logging.py
│   │   ├── security.py
│   │   └── exceptions.py
│   ├── db/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── session.py
│   │   └── migrations/
│   ├── middleware/
│   │   ├── __init__.py
│   │   └── request_logger.py
│   ├── modules/
│   │   ├── users/
│   │   │   ├── __init__.py
│   │   │   ├── models/
│   │   │   │   ├── __init__.py
│   │   │   │   └── user.py
│   │   │   ├── schemas/
│   │   │   │   ├── __init__.py
│   │   │   │   └── user_schema.py
│   │   │   ├── routes/
│   │   │   │   ├── __init__.py
│   │   │   │   └── user_routes.py
│   │   │   ├── services/
│   │   │   │   ├── __init__.py
│   │   │   │   └── user_service.py
│   │   │   ├── repositories/
│   │   │   │   ├── __init__.py
│   │   │   │   └── user_repository.py
│   │   │   ├── dependencies/
│   │   │   │   ├── __init__.py
│   │   │   │   └── user_dependencies.py
│   │   │   └── tests/
│   │   │       ├── __init__.py
│   │   │       ├── test_routes.py
│   │   │       └── test_services.py
│   │   └── bookings/
│   │       └── same structure as users
│   └── utils/
│       ├── __init__.py
│       └── responses.py
├── tests/
│   ├── __init__.py
│   └── conftest.py
└── scripts/
    ├── wait_for_db.py
    └── entrypoint.sh

For FastAPI generation rules:

- Use FastAPI.
- Use APIRouter.
- Use PostgreSQL by default.
- Use Redis by default.
- Use SQLAlchemy 2.x.
- Use Alembic.
- Use Pydantic schemas.
- Use dependency injection.
- Use modular module-based architecture.
- Add health check endpoint at `/api/v1/health`.
- Add request logging middleware.
- Add global exception handlers.
- Add structured logging.
- Add config using pydantic-settings.
- Add service layer.
- Add repository layer.
- Add route layer.
- Add schemas folder.
- Add models folder.
- Add tests.
- Keep business logic out of routes.
- Keep database queries inside repositories.
- Keep orchestration inside services.
- Keep request/response validation inside schemas.

Microservice command behavior:

backend-cli start drf-microservices hotel_system customer booking payment

Should generate:

hotel_system/
├── README.md
├── docker-compose.yml
├── .env.example
├── gateway/
│   ├── Dockerfile
│   ├── README.md
│   └── nginx.conf
├── shared/
│   ├── README.md
│   ├── contracts/
│   └── events/
└── services/
    ├── customer_service/
    │   ├── full DRF project structure
    │   ├── Dockerfile
    │   ├── .env.example
    │   └── README.md
    ├── booking_service/
    │   ├── full DRF project structure
    │   ├── Dockerfile
    │   ├── .env.example
    │   └── README.md
    └── payment_service/
        ├── full DRF project structure
        ├── Dockerfile
        ├── .env.example
        └── README.md

backend-cli start fastapi-microservices hotel_system customer booking payment

Should generate the same microservice parent structure, but each service should be a FastAPI service.

Microservice rules:

- Each service must have its own app/project.
- Each service must have its own database connection.
- Each service must have its own Redis config.
- Each service must have its own health endpoint.
- Each service must have its own Dockerfile.
- Each service must have its own README.
- Each service must expose versioned APIs.
- Services must not share databases.
- Services must communicate only through HTTP APIs or events.
- Add docker-compose services for each backend service.
- Add separate PostgreSQL database container for each service.
- Add Redis container.
- Add API gateway/nginx folder.
- Add shared contracts folder.
- Add comments explaining service boundaries.

Example microservice business rule:

If customer data belongs to customer_service and booking data belongs to booking_service:

- booking_service must not read the customer_service database.
- booking_service may store customer_id as an external reference.
- booking_service should verify customer_id by calling customer_service API or by using an event-driven local cache.
- Generated code should include comments showing this rule.

Docker Compose rules:

For monolith projects, docker-compose.yml must include:

- backend
- postgres
- redis
- celery_worker if Django DRF
- celery_beat if Django DRF
- optional nginx config if production profile is enabled

For microservice projects, docker-compose.yml must include:

- gateway
- one backend container per service
- one postgres container per service
- redis
- optional worker containers where applicable

README rules:

Generate a detailed README with:

- Project overview
- Folder structure
- Setup without Docker
- Setup with Docker
- Environment variables
- Running migrations
- Creating superuser for Django
- Running tests
- API docs URL
- Health check URL
- Adding a new app/service
- Deployment notes
- Microservice communication notes if microservice mode is used

Generated code quality rules:

- Code must be runnable.
- Do not generate empty placeholder files unless required by Python package structure.
- Do not generate fake TODO-only files.
- Use type hints.
- Use clear naming.
- Use production-style defaults.
- Use environment variables for secrets.
- Never hardcode database passwords in application code.
- Use `.env.example` for sample values.
- Add helpful comments only for architecture decisions.
- Avoid over-engineering.
- Keep generated code simple but production-ready.

The final output of the CLI should print:

- Project path
- Framework used
- Project type: monolith or microservices
- Created apps/services
- Next commands to run

Example final CLI output:

Project created successfully.

Framework: Django REST Framework
Type: Monolith
Project: hotel_project
Apps: users, bookings

Next steps:
cd hotel_project
cp .env.example .env
docker compose up --build
open http://localhost:8000/api/docs/