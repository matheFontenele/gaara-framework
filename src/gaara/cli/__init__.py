"""GAARA CLI entrypoint (Phase 0 stub)."""

import typer

app = typer.Typer(
    help="GAARA Framework — local-first agent & skill manager (MVP, Linux).", no_args_is_help=True
)


def main() -> None:
    """Console-script entrypoint."""
    app()
