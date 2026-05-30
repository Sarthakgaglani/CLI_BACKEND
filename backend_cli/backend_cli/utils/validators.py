import re
from typing import List
from backend_cli.exceptions import ValidationError

RESERVED_NAMES = {
    "django", "flask", "fastapi", "admin", "auth", "test", "tests",
    "migrations", "static", "media", "settings", "config", "urls",
    "views", "models", "forms", "signals", "tasks", "celery",
    "redis", "postgres", "database", "db", "api", "app", "apps",
    "common", "core", "shared", "utils", "helpers", "services",
    "schemas", "routes", "main", "init", "base", "abstract",
    "True", "False", "None", "and", "as", "assert", "async",
    "await", "break", "class", "continue", "def", "del", "elif",
    "else", "except", "finally", "for", "from", "global", "if",
    "import", "in", "is", "lambda", "nonlocal", "not", "or",
    "pass", "raise", "return", "try", "while", "with", "yield",
    "type", "list", "dict", "set", "tuple", "str", "int", "float",
}

VALID_FRAMEWORKS = {"drf", "fastapi", "drf-microservices", "fastapi-microservices"}


def validate_framework(framework: str) -> None:
    if framework not in VALID_FRAMEWORKS:
        raise ValidationError(
            f"Invalid framework '{framework}'. Choose from: {', '.join(sorted(VALID_FRAMEWORKS))}"
        )


def validate_name(name: str, label: str = "name") -> None:
    if not re.match(r'^[a-z][a-z0-9_]*$', name):
        raise ValidationError(
            f"Invalid {label} '{name}'. Must be lowercase snake_case (start with letter, only a-z, 0-9, _)."
        )
    if name in RESERVED_NAMES:
        raise ValidationError(
            f"'{name}' is a reserved name and cannot be used as a {label}."
        )


def validate_no_duplicates(names: List[str]) -> None:
    seen = set()
    for name in names:
        if name in seen:
            raise ValidationError(f"Duplicate app/service name: '{name}'")
        seen.add(name)
