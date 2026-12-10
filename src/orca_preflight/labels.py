"""Libellés lisibles des réglages Orca visés par les règles, dans la langue d'Orca.

Source : languages/orca/<code>.json, extrait d'Orca 2.5.3 (scripts/extract_orca_labels.py), pour que l'utilisateur
retrouve le réglage dans son interface. Quand le libellé d'Orca seul est ambigu (« Paroi extérieure » sert à la
vitesse et à l'accélération), on y ajoute une précision : formulée à la main dans la section « settings » des
langues traduites (« Paroi extérieure (vitesse) », « Type de support »), sinon « libellé (mot d'Orca) ».
Clé ou valeur inconnue : affichée telle quelle.
"""
from __future__ import annotations

from . import languages, values


def _orca(key: str, lang: str) -> dict:
    for code in (lang, languages.FALLBACK):
        entry = languages.orca(code).get("settings", {}).get(key)
        if isinstance(entry, dict):
            return entry
    return {}


def label(key: str, lang: str) -> str:
    for code in (lang, languages.FALLBACK):
        hand = languages.raw(code).get("settings", {}).get(key)
        if isinstance(hand, str) and hand:
            return hand
        entry = languages.orca(code).get("settings", {}).get(key)
        if isinstance(entry, dict) and entry.get("label"):
            q = entry.get("qualifier")
            return f"{entry['label']} ({q})" if q else entry["label"]
    return key


def value_text(key: str, value: str | None, lang: str) -> str | None:
    if value is None:
        return None
    for code in (lang, languages.FALLBACK):
        text = languages.orca(code).get("settings", {}).get(key, {}).get("values", {}).get(value)
        if text:
            return text
    return value


def change_text(key: str, current: str | None, proposed: str | None, lang: str) -> str:
    """« Libellé : actuel → proposé unité ».

    Actuel absent : « Libellé : → proposé » ; rien de proposé : « Libellé : actuel unité → — ».
    """
    unit = _orca(key, lang).get("unit")
    cur, prop = value_text(key, current, lang), value_text(key, proposed, lang)

    def num(v: str | None) -> str | None:
        return f"{v} {unit}" if v is not None and unit and values.to_float(v) is not None else v

    cur_s = num(cur) if prop is None else cur   # l'unité suit la dernière valeur affichée
    prop_s = num(prop) if prop is not None else "—"
    return f"{label(key, lang)}{sep(lang)}{cur_s + ' ' if cur_s is not None else ''}→ {prop_s}"


def sep(lang: str) -> str:
    """Entre un libellé et sa valeur : propre à la langue (« : » espacé en français), « : » collé par défaut."""
    s = languages.raw(lang).get("meta", {}).get("label_separator")
    return s if isinstance(s, str) and s else ": "
