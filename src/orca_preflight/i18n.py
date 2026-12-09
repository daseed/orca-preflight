"""Textes d'interface fr/en. Les textes des règles vivent dans les JSON de règles."""
from __future__ import annotations

UI_TEXT: dict[str, dict[str, str]] = {
    "fr": {
        "object_override_note": "Réglage propre à l'objet : à corriger dans les réglages de l'objet.",
        "limited_by": "Limité par le {profile} du slot {slot}.",
        "same_fix_as": "Même correction que : {title}",
        "filament_conflict": "Les filaments chargés demandent des plages incompatibles pour ce réglage.",
        "model_unavailable": "Analyse du modèle indisponible (numpy absent).",
    },
    "en": {
        "object_override_note": "Object-specific setting: fix it in the object's settings.",
        "limited_by": "Limited by the {profile} in slot {slot}.",
        "same_fix_as": "Same fix as: {title}",
        "filament_conflict": "The loaded filaments require incompatible ranges for this setting.",
        "model_unavailable": "Model analysis unavailable (numpy missing).",
    },
}


def lang_from(app_language: str) -> str:
    return "fr" if (app_language or "").lower().startswith("fr") else "en"


def t(lang: str, key: str, **fmt) -> str:
    table = UI_TEXT.get(lang, UI_TEXT["en"])
    text = table.get(key, UI_TEXT["en"].get(key, key))
    return text.format(**fmt) if fmt else text
