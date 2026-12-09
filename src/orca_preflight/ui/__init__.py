"""Page HTML de l'onglet Preflight : un seul document, CSS et JS insérés inline."""
from __future__ import annotations

from importlib import resources


def _read(name: str) -> str:
    return resources.files(__package__).joinpath(name).read_text(encoding="utf-8")


def render_page() -> str:
    return _read("page.html").replace("/*__CSS__*/", _read("page.css")).replace("/*__JS__*/", _read("page.js"))
