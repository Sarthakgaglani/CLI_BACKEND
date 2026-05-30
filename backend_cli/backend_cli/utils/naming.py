import re


def to_pascal_case(name: str) -> str:
    return "".join(word.capitalize() for word in name.split("_"))


def to_title(name: str) -> str:
    return name.replace("_", " ").title()


def is_snake_case_compatible(name: str) -> bool:
    return bool(re.match(r'^[a-z][a-z0-9_]*$', name))
