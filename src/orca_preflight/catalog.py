"""Catalogue des réglages Traitement et Filament qu'une règle perso peut viser.

Source : rules/data/catalog.json, généré depuis Orca 2.5.3 par scripts/extract_orca_labels.py (onglet, groupe et type
de chaque réglage, dans l'ordre de l'interface d'Orca). Libellés : languages/orca/<code>.json (labels.py, et les
sections « pages » et « groups » pour les onglets et les groupes).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources

from . import languages
from .types import Target, as_object

_entries: dict[str, CatalogEntry] | None = None


@dataclass(frozen=True)
class CatalogEntry:
    key: str
    target: Target
    page: str      # msgid anglais d'Orca (« Quality », « Cooling »)
    group: str     # msgid anglais d'Orca, "" si hors groupe
    type: str      # int, float, percent, bool, enum
    values: tuple[str, ...]
    min: float | None
    max: float | None


def _load() -> dict[str, CatalogEntry]:
    global _entries
    if _entries is None:
        raw = as_object(json.loads((resources.files("orca_preflight.rules") / "data" / "catalog.json")
                                   .read_text(encoding="utf-8")).get("settings"))
        _entries = {k: CatalogEntry(key=k, target=Target(v["target"]), page=v["page"], group=v["group"],
                                    type=v["type"], values=tuple(v.get("values") or ()), min=v.get("min"),
                                    max=v.get("max"))
                    for k, v in raw.items()}
    return _entries


def entry(key: str) -> CatalogEntry | None:
    return _load().get(key)


def entries() -> list[CatalogEntry]:
    """Toutes les entrées, dans l'ordre de l'interface d'Orca."""
    return list(_load().values())


def _text(section: str, msgid: str, lang: str) -> str:
    for code in (lang, languages.FALLBACK):
        t = as_object(languages.orca(code).get(section)).get(msgid)
        if isinstance(t, str) and t:
            return t
    return msgid


def page_label(page: str, lang: str) -> str:
    return _text("pages", page, lang)


def group_label(group: str, lang: str) -> str:
    return _text("groups", group, lang) if group else ""
