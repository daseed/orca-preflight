"""Textes du plugin par langue : un fichier `<code>.json` par langue traduite (codes d'Orca : fr, de, pt_BR, zh_CN…).

Repli texte par texte : la langue demandée, puis l'anglais, puis rien (l'appelant affiche alors la clé).
Le sous-dossier `orca/` est généré par `scripts/extract_orca_labels.py` : libellés des réglages tirés d'Orca.
"""
from __future__ import annotations

import json
from importlib import resources

from ..types import JSONObject, as_object, is_object

DIR = resources.files("orca_preflight.languages")
FALLBACK = "en"
_cache: dict[tuple[str, str], JSONObject] = {}


def clear_cache() -> None:
    _cache.clear()


def _load(sub: str, code: str) -> JSONObject:
    if (sub, code) not in _cache:
        path = DIR / sub / f"{code}.json" if sub else DIR / f"{code}.json"
        try:
            data: object = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        _cache[(sub, code)] = as_object(data)
    return _cache[(sub, code)]


def raw(code: str) -> JSONObject:
    """Contenu du fichier écrit à la main (dict vide si absent)."""
    return _load("", code)


def orca(code: str) -> JSONObject:
    """Contenu du fichier généré depuis Orca (dict vide si absent)."""
    return _load("orca", code)


def available() -> list[str]:
    """Langues traduites (fichier écrit à la main)."""
    return sorted(p.name[:-5] for p in DIR.iterdir() if p.name.endswith(".json"))


def _orca_codes() -> set[str]:
    folder = DIR / "orca"
    return {p.name[:-5] for p in folder.iterdir() if p.name.endswith(".json")} if folder.is_dir() else set()


def resolve(orca_language: str | None) -> str:
    """Code de langue d'Orca (« de_DE », « pt_BR ») → code exact, langue seule, sinon anglais.

    Une langue d'Orca non traduite (« hu ») est gardée : ses textes retombent sur l'anglais, mais les noms de
    réglages restent ceux de l'Orca de l'utilisateur (languages/orca/hu.json)."""
    have = set(available()) | _orca_codes()
    code = (orca_language or "").replace("-", "_")
    for cand in (code, code.split("_")[0]):
        if cand in have:
            return cand
    return FALLBACK


def section(lang: str, name: str) -> JSONObject:
    """Une section (« ui », « validation »…) fusionnée : l'anglais complété par la langue demandée."""
    base = as_object(raw(FALLBACK).get(name))
    over = as_object(raw(lang).get(name)) if lang != FALLBACK else {}
    return {**base, **over}


def text(lang: str, *path: str) -> str | None:
    for code in (lang, FALLBACK):
        node: object = raw(code)
        for p in path:
            node = node.get(p) if is_object(node) else None
        if isinstance(node, str) and node:
            return node
    return None
