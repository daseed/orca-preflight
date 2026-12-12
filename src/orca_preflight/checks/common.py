"""Outils communs aux contrôles : bornes d'une règle à un niveau, plafonds machine, construction de Finding."""
from __future__ import annotations

import math

from .. import catalog, i18n, values
from ..rules.loader import Rule
from ..types import Change, Correction, Finding, Level, Severity, Target


def setting_key(rule: Rule) -> str:
    """Réglage visé par une règle de profil (`key` est obligatoire dans un profil, vérifié par les tests)."""
    if rule.key is None:
        raise ValueError(f"règle {rule.id!r} sans réglage")
    return rule.key


def rule_text(rule: Rule, lang: str) -> dict[str, str]:
    if rule.custom and rule.key:
        return {"title": catalog.display_label(rule.key, lang), "reason": i18n.t(lang, "custom_reason_" + rule.kind)}
    return rule.text.get(lang) or rule.text.get("en") or {"title": rule.id, "reason": ""}


def active(rule: Rule | None, level: Level) -> bool:
    return bool(rule and rule.enabled and level.value in rule.levels)


def condition_met(rule: Rule, config: dict[str, str]) -> bool:
    """Conditions d'une règle de profil sur la configuration complète (plateau en cours, mode vase…).
    Réglage absent : condition non remplie, la règle est ignorée plutôt que de risquer un faux constat."""
    return all(values.first(config.get(k, "")) in allowed for k, allowed in rule.condition.items())


# kinds « shell_thickness » (minimum en mm) et « shell_layers » (minimum en couches) : nombre de couches pleines → réglage d'épaisseur minimale associé. Orca imprime
# max(couches, ⌈épaisseur / hauteur de couche⌉) couches pleines (PrintConfig.cpp v2.5.3, top/bottom_shell_thickness).
SHELL_KINDS = frozenset({"shell_thickness", "shell_layers"})
SHELL_THICKNESS = {"top_shell_layers": "top_shell_thickness", "bottom_shell_layers": "bottom_shell_thickness"}


def shell_layers(layers: float, thickness: float | None, layer_height: float) -> int:
    """Couches pleines réellement imprimées."""
    by_thickness = math.ceil(thickness / layer_height - 1e-9) if thickness else 0
    return max(int(layers), by_thickness)


def bounds(rule: Rule, level: Level, printer: dict[str, str]) -> tuple[float | None, float | None]:
    b = rule.levels.get(level.value, {})
    lo: float | None = b.get("min")
    hi: float | None = b.get("max")
    if rule.kind == "nozzle_ratio":
        nozzle = values.to_float(printer.get("nozzle_diameter", ""))
        if nozzle is None:
            return None, None
        lo = lo * nozzle if lo is not None else None
        hi = hi * nozzle if hi is not None else None
    return lo, hi


# Réglages de mouvement plafonnés par les limites machine (liste explicite : fan_max_speed est un %).
SPEED_KEYS = frozenset({"outer_wall_speed", "inner_wall_speed", "sparse_infill_speed", "internal_solid_infill_speed",
                        "top_surface_speed", "gap_infill_speed", "support_speed", "support_interface_speed",
                        "bridge_speed", "initial_layer_speed", "initial_layer_infill_speed", "travel_speed"})
ACCEL_KEYS = frozenset({"default_acceleration", "outer_wall_acceleration", "inner_wall_acceleration",
                        "top_surface_acceleration", "sparse_infill_acceleration", "internal_solid_infill_acceleration",
                        "bridge_acceleration", "initial_layer_acceleration", "travel_acceleration"})


def machine_cap(key: str, printer: dict[str, str]) -> float | None:
    if key in SPEED_KEYS:
        caps = [values.to_float(printer.get(k, "")) for k in ("machine_max_speed_x", "machine_max_speed_y")]
    elif key in ACCEL_KEYS:
        caps = [values.to_float(printer.get("machine_max_acceleration_extruding", ""))]
    else:
        return None
    caps = [c for c in caps if c is not None and c > 0]
    return min(caps) if caps else None


def finding_id(rule_id: str, target: Target, slot: int | None = None, obj: str | None = None) -> str:
    return f"{rule_id}|{target.value}|{slot or ''}|{obj or ''}"


def make_finding(rule: Rule, lang: str, target: Target, raw_current: str, proposed: str | None,
                 slot: int | None = None, obj: str | None = None, note: str | None = None,
                 fixable: bool = True, severity: Severity | None = None, rule_id: str | None = None,
                 key: str | None = None, title: str | None = None, reason: str | None = None) -> Finding:
    txt = rule_text(rule, lang)
    key = key or rule.key
    sev = severity or rule.severity
    corrections: list[Correction] = []
    if fixable and proposed is not None and key is not None:

        corrections = [Correction(target, key, values.replace_first(raw_current, proposed),
                                  slot if target == Target.FILAMENT else None)]
    rid = rule_id or rule.id
    return Finding(id=finding_id(rid, target, slot if target == Target.FILAMENT else None, obj), rule_id=rid,
                   severity=sev, title=title or txt["title"], reason=reason or txt["reason"], key=key,
                   corrections=corrections, note=note,
                   object_name=obj, checked=sev != Severity.INFO,
                   slot=slot if target == Target.FILAMENT else None,
                   changes=[Change(key, values.first(raw_current), proposed)] if key else [], custom=rule.custom)
