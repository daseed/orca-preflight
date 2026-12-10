"""Textes d'interface : lus dans languages/<code>.json, avec repli sur l'anglais."""
from __future__ import annotations

from . import languages


def lang_from(app_language: str) -> str:
    return languages.resolve(app_language)


def t(lang: str, key: str, **fmt: object) -> str:
    text = languages.text(lang, "ui", key) or key
    return text.format(**fmt) if fmt else text


def ui(lang: str) -> dict[str, str]:
    """Tous les textes d'interface d'une langue, pour la page."""
    return languages.section(lang, "ui")


def validation(lang: str, errors: dict[str, str]) -> dict[str, str]:
    """Codes d'erreur de validation des Règles → messages dans la langue."""
    return {cell: languages.text(lang, "validation", code) or code for cell, code in errors.items()}
