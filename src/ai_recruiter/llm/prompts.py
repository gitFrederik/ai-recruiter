"""Jinja2 prompt-template loader. Standalone — no upstream package deps."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

PROMPTS_DIR = Path(__file__).resolve().parents[3] / "prompts"


def jinja_env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(PROMPTS_DIR)),
        autoescape=select_autoescape(default=False),
        keep_trailing_newline=True,
    )


def render(template_name: str, **kwargs: object) -> str:
    return jinja_env().get_template(template_name).render(**kwargs)
