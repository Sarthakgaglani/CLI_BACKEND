# backend-cli

Production-ready backend project scaffolding CLI.

## Installation

```bash
pip install -e .
```

## Usage

```bash
backend-cli start <framework> <project_name> <apps_or_services...>
```

### Frameworks

- `drf` — Django REST Framework monolith
- `fastapi` — FastAPI monolith
- `drf-microservices` — Django REST Framework microservices
- `fastapi-microservices` — FastAPI microservices

### Examples

```bash
# DRF monolith
backend-cli start drf hotel_project users bookings rooms

# FastAPI monolith
backend-cli start fastapi shop_api products orders customers

# DRF microservices
backend-cli start drf-microservices ecommerce users products orders

# FastAPI microservices
backend-cli start fastapi-microservices platform auth inventory payments
```

## Generated Project Structure

### DRF Monolith

```
hotel_project/
├── manage.py
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── requirements.txt
├── Makefile
├── hotel_project/
│   ├── settings/
│   │   ├── base.py
│   │   ├── dev.py
│   │   ├── prod.py
│   │   └── test.py
│   ├── urls.py
│   ├── wsgi.py
│   ├── asgi.py
│   └── celery.py
├── apps/
│   └── users/
│       ├── models/
│       ├── serializers/
│       ├── views/
│       ├── services/
│       ├── selectors/
│       ├── permissions/
│       ├── filters/
│       ├── tasks/
│       └── tests/
├── common/
│   ├── exceptions.py
│   ├── middleware.py
│   ├── pagination.py
│   ├── permissions.py
│   ├── responses.py
│   ├── logging.py
│   ├── health.py
│   └── utils.py
└── scripts/
    ├── entrypoint.sh
    └── wait_for_db.py
```

### FastAPI Monolith

```
shop_api/
├── app/
│   ├── main.py
│   ├── core/
│   │   ├── config.py
│   │   └── security.py
│   ├── db/
│   │   ├── session.py
│   │   └── base.py
│   ├── modules/
│   │   └── products/
│   │       ├── model.py
│   │       ├── schema.py
│   │       ├── routes.py
│   │       ├── service.py
│   │       └── repository.py
│   └── common/
├── alembic/
├── Dockerfile
└── docker-compose.yml
```
