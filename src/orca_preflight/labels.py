"""Libellés lisibles des réglages Orca visés par les règles.

Textes repris de l'interface d'Orca 2.5.3 (PrintConfig.cpp et sa traduction française) pour que l'utilisateur
retrouve le réglage. Quand le libellé d'Orca seul est ambigu (« Paroi extérieure » sert à la vitesse et à
l'accélération, « Type » au support), on précise la section entre parenthèses ou on complète le nom.
Clé ou valeur absente de la table : affichée telle quelle.
"""
from __future__ import annotations

from . import values

_YES_NO = {"0": ("Non", "No"), "1": ("Oui", "Yes")}

LABELS: dict[str, dict] = {
    "enable_support": {"fr": "Activer les supports", "en": "Enable support", "values": _YES_NO},
    "support_type": {"fr": "Type de support", "en": "Support type", "values": {
        "normal(auto)": ("Normal (auto)", "Normal (auto)"),
        "tree(auto)": ("Arbre (auto)", "Tree (auto)"),
        "normal(manual)": ("Normal (manuel)", "Normal (manual)"),
        "tree(manual)": ("Arbre (manuel)", "Tree (manual)"),
    }},
    "brim_type": {"fr": "Type de bordure", "en": "Brim type", "values": {
        "auto_brim": ("Auto", "Auto"),
        "brim_ears": ("Sur les angles uniquement", "Mouse ear"),
        "painted": ("Peint", "Painted"),
        "outer_only": ("Bordure extérieure uniquement", "Outer brim only"),
        "inner_only": ("Bordure intérieure uniquement", "Inner brim only"),
        "outer_and_inner": ("Bordure extérieure et intérieure", "Outer and inner brim"),
        "no_brim": ("Sans bord", "No-brim"),
        "leading_edge_only": ("Bord d'attaque uniquement", "Leading edge only"),
    }},
    "brim_width": {"fr": "Largeur de la bordure", "en": "Brim width", "unit": "mm"},
    "ironing_type": {"fr": "Type de lissage", "en": "Ironing type", "values": {
        "no ironing": ("Pas de lissage", "No ironing"),
        "top": ("Surfaces supérieures", "All top surfaces"),
        "topmost": ("Surface la plus élevée", "Topmost surface only"),
        "solid": ("Toutes les couches pleines", "All solid layers"),
    }},
    "fan_max_speed": {"fr": "Vitesse du ventilateur (seuil maximal)", "en": "Fan speed (max fan speed threshold)",
                      "unit": "%"},
    "layer_height": {"fr": "Hauteur de couche", "en": "Layer height", "unit": "mm"},
    "outer_wall_speed": {"fr": "Paroi extérieure (vitesse)", "en": "Outer wall (speed)", "unit": "mm/s"},
    "inner_wall_speed": {"fr": "Paroi intérieure (vitesse)", "en": "Inner wall (speed)", "unit": "mm/s"},
    "outer_wall_acceleration": {"fr": "Paroi extérieure (accélération)", "en": "Outer wall (acceleration)",
                                "unit": "mm/s²"},
}


def _idx(lang: str) -> int:
    return 0 if lang == "fr" else 1


def label(key: str, lang: str) -> str:
    entry = LABELS.get(key)
    return entry.get("fr" if lang == "fr" else "en", key) if entry else key


def value_text(key: str, value: str | None, lang: str) -> str | None:
    if value is None:
        return None
    pair = LABELS.get(key, {}).get("values", {}).get(value)
    return pair[_idx(lang)] if pair else value


def change_text(key: str, current: str | None, proposed: str | None, lang: str) -> str:
    """« Libellé : actuel → proposé unité ».

    Actuel absent : « Libellé : → proposé » ; rien de proposé : « Libellé : actuel unité → — ».
    """
    unit = LABELS.get(key, {}).get("unit")
    cur, prop = value_text(key, current, lang), value_text(key, proposed, lang)

    def num(v: str | None) -> str | None:
        return f"{v} {unit}" if v is not None and unit and values.to_float(v) is not None else v

    cur_s = num(cur) if prop is None else cur   # l'unité suit la dernière valeur affichée
    prop_s = num(prop) if prop is not None else "—"
    return f"{label(key, lang)}{sep(lang)}{cur_s + ' ' if cur_s is not None else ''}→ {prop_s}"


def sep(lang: str) -> str:
    """Entre un libellé et sa valeur : « : » espacé en français, « : » collé ailleurs."""
    return " : " if lang == "fr" else ": "
