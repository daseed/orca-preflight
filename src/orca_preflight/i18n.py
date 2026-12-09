"""Textes d'interface fr/en. Les textes des règles vivent dans les JSON de règles."""
from __future__ import annotations

UI_TEXT: dict[str, dict[str, str]] = {
    "fr": {
        "object_override_note": "Réglage propre à l'objet : à corriger dans les réglages de l'objet.",
        "limited_by": "Limité par le {profile} du slot {slot}.",
        "same_fix_as": "Même correction que : {title}",
        "filament_conflict": "Les filaments chargés demandent des plages incompatibles pour ce réglage.",
        "model_unavailable": "Analyse du modèle indisponible (numpy absent).",
        "baseline_title": "{label} : écart de {pct} % avec le preset d'origine",
        "baseline_reason": "Cette valeur s'éloigne fortement de celle prévue par le fabricant pour cette machine et ce filament ; vérifiez qu'il s'agit d'un choix volontaire.",
        "shared_preset": "Le preset {name} est partagé par les slots {slots} : la modification les concerne tous.",
        "filament_deferred": "Un seul preset filament est modifié par application (sinon Orca demande de sauver ou d'abandonner les changements) : relancez l'analyse puis appliquez pour traiter celle-ci.",
    },
    "en": {
        "object_override_note": "Object-specific setting: fix it in the object's settings.",
        "limited_by": "Limited by the {profile} in slot {slot}.",
        "same_fix_as": "Same fix as: {title}",
        "filament_conflict": "The loaded filaments require incompatible ranges for this setting.",
        "model_unavailable": "Model analysis unavailable (numpy missing).",
        "baseline_title": "{label}: {pct}% away from the original preset",
        "baseline_reason": "This value is far from the manufacturer's value for this machine and filament; make sure it is intentional.",
        "shared_preset": "Preset {name} is shared by slots {slots}: the change affects all of them.",
        "filament_deferred": "Only one filament preset is changed per apply (otherwise Orca asks to save or discard changes): re-run the analysis and apply again to fix this one.",
    },
}


def lang_from(app_language: str) -> str:
    return "fr" if (app_language or "").lower().startswith("fr") else "en"


def t(lang: str, key: str, **fmt) -> str:
    table = UI_TEXT.get(lang, UI_TEXT["en"])
    text = table.get(key, UI_TEXT["en"].get(key, key))
    return text.format(**fmt) if fmt else text
