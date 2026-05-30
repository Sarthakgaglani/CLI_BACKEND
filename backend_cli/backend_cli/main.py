import typer
from typing import List
from backend_cli.commands.start import start_command

app = typer.Typer(
    name="backend-cli",
    help="Production-ready backend project scaffolding CLI.",
    no_args_is_help=True,
)

app.command("start")(start_command)

# Add a hidden version command to prevent Typer from collapsing the single command
@app.command("version", hidden=True)
def version_command():
    """Show version."""
    typer.echo("backend-cli 1.0.0")

if __name__ == "__main__":
    app()
