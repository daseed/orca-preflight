"""Textes du plugin par langue : un fichier `<code>.json` par langue traduite (codes d'Orca : fr, de, pt_BR, zh_CN…).

Repli texte par texte : la langue demandée, puis l'anglais, puis rien (l'appelant affiche alors la clé).
Le sous-dossier `orca/` est généré par `scripts/extract_orca_labels.py` : libellés des réglages tirés d'Orca.
"""
from __future__ import annotations

import json
from importlib import resources

DIR = resources.files("orca_preflight.languages")
FALLBACK = "en"
_cache: dict[tuple[str, str], dict] = {}


def clear_cache() -> None:
    _cache.clear()


def _load(sub: str, code: str) -> dict:
    if (sub, code) not in _cache:
        path = DIR / sub / f"{code}.json" if sub else DIR / f"{code}.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        _cache[(sub, code)] = data if isinstance(data, dict) else {}
    return _cache[(sub, code)]


def raw(code: str) -> dict:
    """Contenu du fichier écrit à la main (dict vide si absent)."""
    return _load("", code)


def orca(code: str) -> dict:
    """Contenu du fichier généré depuis Orca (dict vide si absent)."""
    return _load("orca", code)


def available() -> list[str]:
    return sorted(p.name[:-5] for p in DIR.iterdir() if p.name.endswith(".json"))


def resolve(orca_language: str | None) -> str:
    """Code de langue d'Orca (« de_DE », « pt_BR ») → fichier à utiliser : code exact, langue seule, sinon anglais."""
    have = set(available())
    code = (orca_language or "").replace("-", "_")
    for cand in (code, code.split("_")[0]):
        if cand in have:
            return cand
    return FALLBACK


def section(lang: str, name: str) -> dict:
    """Une section (« ui », « validation »…) fusionnée : l'anglais complété par la langue demandée."""
    base = raw(FALLBACK).get(name)
    over = raw(lang).get(name) if lang != FALLBACK else None
    return {**(base if isinstance(base, dict) else {}), **(over if isinstance(over, dict) else {})}


def text(lang: str, *path: str) -> str | None:
    for code in (lang, FALLBACK):
        node = raw(code)
        for p in path:
            node = node.get(p) if isinstance(node, dict) else None
        if isinstance(node, str) and node:
            return node
    return None
