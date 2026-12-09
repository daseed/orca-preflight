"""Outils communs aux contrôles : bornes d'une règle à un niveau, plafonds machine, construction de Finding."""
from __future__ import annotations

from .. import values
from ..rules.loader import Rule
from ..types import Correction, Finding, Level, Severity, Target


def rule_text(rule: Rule, lang: str) -> dict[str, str]:
    return rule.text.get(lang) or rule.text.get("en") or {"title": rule.id, "reason": ""}


def active(rule: Rule | None, level: Level) -> bool:
    return bool(rule and rule.enabled and level.value in rule.levels)


def bounds(rule: Rule, level: Level, printer: dict[str, str]) -> tuple[float | None, float | None]:
    b = rule.levels.get(level.value, {})
    lo, hi = b.get("min"), b.get("max")
    if rule.kind == "nozzle_ratio":
        nozzle = values.to_float(printer.get("nozzle_diameter", ""))
        if nozzle is None:
            return None, None
        lo = lo * nozzle if lo is not None else None
        hi = hi * nozzle if hi is not None else None
    return lo, hi


def machine_cap(key: str, printer: dict[str, str]) -> float | None:
    if key.endswith("_speed"):
        caps = [values.to_float(printer.get(k, "")) for k in ("machine_max_speed_x", "machine_max_speed_y")]
    elif key.endswith("_acceleration"):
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
    corrections = []
    if fixable and proposed is not None:
        corrections = [Correction(target, key, values.replace_first(raw_current, proposed),
                                  slot if target == Target.FILAMENT else None)]
    rid = rule_id or rule.id
    return Finding(id=finding_id(rid, target, slot if target == Target.FILAMENT else None, obj), rule_id=rid,
                   severity=sev, title=title or txt["title"], reason=reason or txt["reason"], key=key,
                   current=values.first(raw_current), proposed=proposed, corrections=corrections, note=note,
                   object_name=obj, checked=sev != Severity.INFO)
