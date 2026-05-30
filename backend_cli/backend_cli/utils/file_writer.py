import os
from pathlib import Path


def write_file(path: str, content: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="\n", encoding="utf-8") as f:
        f.write(content)


def make_dir(path: str) -> None:
    Path(path).mkdir(parents=True, exist_ok=True)


def write_empty_init(path: str) -> None:
    write_file(os.path.join(path, "__init__.py"), "")
