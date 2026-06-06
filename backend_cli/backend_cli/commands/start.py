import typer
from typing import List
from rich.console import Console
from rich.panel import Panel
from backend_cli.exceptions import ValidationError, GeneratorError
from backend_cli.utils.validators import validate_framework, validate_name, validate_no_duplicates
from backend_cli.generators.drf_generator import DRFGenerator
from backend_cli.generators.fastapi_generator import FastAPIGenerator
from backend_cli.generators.drf_microservices_generator import DRFMicroservicesGenerator
from backend_cli.generators.fastapi_microservices_generator import FastAPIMicroservicesGenerator

console = Console()


def start_command(
    framework: str = typer.Argument(..., help="Framework: drf | fastapi | drf-microservices | fastapi-microservices"),
    project_name: str = typer.Argument(..., help="Project name (snake_case)"),
    apps: List[str] = typer.Argument(..., help="App/service names (snake_case)"),
):
    """Scaffold a new production-ready backend project."""
    try:
        validate_framework(framework)
        validate_name(project_name, "project_name")
        for app in apps:
            validate_name(app, "app/service name")
        validate_no_duplicates(apps)
    except ValidationError as e:
        console.print(f"[bold red]Validation Error:[/bold red] {e}")
        raise typer.Exit(code=1)

    generators = {
        "drf": DRFGenerator,
        "fastapi": FastAPIGenerator,
        "drf-microservices": DRFMicroservicesGenerator,
        "fastapi-microservices": FastAPIMicroservicesGenerator,
    }

    try:
        generator = generators[framework](project_name, apps)
        generator.generate()
    except GeneratorError as e:
        console.print(f"[bold red]Generator Error:[/bold red] {e}")
        raise typer.Exit(code=1)
    except Exception as e:
        console.print(f"[bold red]Unexpected Error:[/bold red] {e}")
        raise typer.Exit(code=1)

    is_microservices = "microservices" in framework
    framework_display = {
        "drf": "Django REST Framework",
        "fastapi": "FastAPI",
        "drf-microservices": "Django REST Framework",
        "fastapi-microservices": "FastAPI",
    }[framework]

    console.print()

    if is_microservices:
        env_steps = "\n".join(
            f"  cp services/{a}_service/.env.example services/{a}_service/.env"
            for a in apps
        )
        next_steps = (
            f"[bold cyan]Next steps:[/bold cyan]\n"
            f"  cd {project_name}\n"
            f"{env_steps}\n"
            f"  docker compose up --build\n"
            f"  open http://localhost:8000/api/{apps[0]}/docs"
        )
    else:
        next_steps = (
            f"[bold cyan]Next steps:[/bold cyan]\n"
            f"  cd {project_name}\n"
            f"  cp .env.example .env\n"
            f"  docker compose up --build\n"
            f"  open http://localhost:8000/docs"
        )

    console.print(Panel.fit(
        f"[bold green]Project created successfully.[/bold green]\n\n"
        f"[bold]Framework:[/bold] {framework_display}\n"
        f"[bold]Type:[/bold] {'Microservices' if is_microservices else 'Monolith'}\n"
        f"[bold]Project:[/bold] {project_name}\n"
        f"[bold]{'Services' if is_microservices else 'Apps'}:[/bold] {', '.join(apps)}\n\n"
        f"{next_steps}",
        title="[bold green]backend-cli[/bold green]",
    ))
