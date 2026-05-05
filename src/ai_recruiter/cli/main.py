"""Typer-based CLI. Primary entrypoint for the demo."""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table

from ai_recruiter.config import get_settings, reset_settings_cache
from ai_recruiter.models import Role
from ai_recruiter.pipelines import PipelineContext, run_evaluation
from ai_recruiter.reports import render_html, render_markdown
from ai_recruiter.storage import init_schema

app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)
console = Console()


@app.command()
def evaluate(
    role: Path = typer.Option(..., "--role", "-r", help="Path to a role YAML."),
    applicants: list[Path] = typer.Option(
        ..., "--applicants", "-a", help="Applicant directory or files (repeatable)."
    ),
    out: Path = typer.Option(Path("./out"), "--out", "-o", help="Output directory."),
    org_id: str | None = typer.Option(None, "--org-id"),
    top_n: int = typer.Option(3, "--top-n", help="Number of finalists in the report."),
    enhance: bool = typer.Option(False, "--enhance/--no-enhance", help="LLM-enhance parsing."),
) -> None:
    """Run an evaluation: parse → filter → score → tournament → bias → report."""
    asyncio.run(_evaluate_async(role, applicants, out, org_id, top_n, enhance))


async def _evaluate_async(
    role_path: Path,
    applicants: list[Path],
    out: Path,
    org_id: str | None,
    top_n: int,
    enhance: bool,
) -> None:
    reset_settings_cache()
    settings = get_settings()
    out.mkdir(parents=True, exist_ok=True)
    await init_schema()

    role = Role.from_yaml(role_path, org_id=org_id or settings.default_org_id)

    console.print(f"[bold]ai-recruiter[/bold] · role: [cyan]{role.title}[/cyan]")
    console.print(
        f"  llm mode: [magenta]{settings.llm_mode}[/magenta]  ·  "
        f"models: {settings.llm_model_primary}/{settings.llm_model_cheap}"
    )

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn(),
        console=console,
        transient=False,
    ) as progress:
        task = progress.add_task("Running pipeline (ingest → filter → score → tournament → bias → report)...", total=None)
        ctx = await run_evaluation(
            role,
            sources=[str(p) for p in applicants],
            org_id=org_id or settings.default_org_id,
            top_n_finalists=top_n,
            enhance_parsing=enhance,
        )
        progress.update(task, description="Pipeline complete.")

    _print_summary(ctx)
    _write_reports(ctx, out)
    console.print(f"\nReports written to [bold]{out}/[/bold]")


def _print_summary(ctx: PipelineContext) -> None:
    console.print()
    console.print("[bold]Funnel:[/bold]")
    console.print(f"  ingested:  {len(ctx.applicants)}")
    console.print(f"  survivors: {len(ctx.survivors)}")
    if ctx.tournament:
        console.print(f"  tournament matches: {len(ctx.tournament.matches)}")

    table = Table(title=f"Top finalists for {ctx.role.title}", show_lines=False)
    table.add_column("Rank", justify="right")
    table.add_column("Name")
    table.add_column("Score", justify="right")
    table.add_column("BT strength", justify="right")
    table.add_column("Top criterion")
    for f in ctx.finalists[:5]:
        top_crit = max(f.rubric.criterion_scores, key=lambda c: c.score)
        table.add_row(
            str(f.rank + 1),
            f.name,
            f"{f.rubric.overall_score:.2f}",
            f"{f.bt_strength:.3f}" if f.bt_strength is not None else "—",
            f"{top_crit.criterion} ({top_crit.score:.1f})",
        )
    console.print(table)

    if ctx.bias_report:
        flag_n = len(ctx.bias_report.flagged_applicants)
        console.print(
            f"[bold]Bias audit:[/bold] τ={ctx.bias_report.kendall_tau:.3f} · "
            f"flagged={flag_n}"
        )
    cost = ctx.evaluation.cost
    console.print(
        f"[bold]Cost:[/bold] ${cost.usd:.4f} "
        f"(in: {cost.input_tokens}, out: {cost.output_tokens})"
    )


def _write_reports(ctx: PipelineContext, out: Path) -> None:
    md = render_markdown(
        role=ctx.role,
        evaluation=ctx.evaluation,
        finalists=ctx.finalists,
        bias_report=ctx.bias_report,
        cost=ctx.evaluation.cost,
    )
    html = render_html(
        role=ctx.role,
        evaluation=ctx.evaluation,
        finalists=ctx.finalists,
        bias_report=ctx.bias_report,
        cost=ctx.evaluation.cost,
    )
    (out / "report.md").write_text(md)
    (out / "report.html").write_text(html)


@app.command("init-db")
def init_db_cmd() -> None:
    """Create database schema (SQLite default)."""
    asyncio.run(init_schema())
    console.print("[green]schema initialized[/green]")


@app.command()
def serve(
    port: int = typer.Option(8000, "--port"),
    host: str = typer.Option("127.0.0.1", "--host"),
    reload: bool = typer.Option(False, "--reload/--no-reload"),
) -> None:
    """Run the FastAPI server."""
    import uvicorn

    uvicorn.run("ai_recruiter.api.app:app", host=host, port=port, reload=reload)


if __name__ == "__main__":
    app()
