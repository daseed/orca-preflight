"""Couche 2 : plages par niveau des profils de vérification (règles process et filament)."""
from __future__ import annotations

import math

from .. import i18n, values
from ..profiles import select_profile
from ..rules.loader import RuleSet
from ..types import Finding, Level, Severity, Snapshot, Target
from .common import active, bounds, machine_cap, make_finding


MACHINE_LIMIT = "machine_limit"   # proposition impossible : plafond machine sous le minimum


def _propose(rule, lo, hi, cur, printer):
    """Valeur proposée si `cur` est hors [lo, hi] (borne la plus proche, arrondie vers l'intérieur de la plage,
    plafonnée machine), MACHINE_LIMIT si le plafond machine empêche d'atteindre la plage, sinon None."""
    q = 10 ** rule.decimals
    if lo is not None and cur < lo:
        p = math.ceil(lo * q - 1e-9) / q
    elif hi is not None and cur > hi:
        p = math.floor(hi * q + 1e-9) / q
    else:
        return None
    cap = machine_cap(rule.key, printer)
    if cap is not None and p > cap:
        if lo is not None and cap < lo:
            return MACHINE_LIMIT
        p = math.floor(cap * q + 1e-9) / q
    return p


def check_settings(snap: Snapshot, ruleset: RuleSet, level: Level, lang: str) -> list[Finding]:
    slots = [(f, select_profile(f, ruleset)) for f in snap.filaments]
    out: list[Finding] = []
    out += _process_rules(snap, slots, level, lang)
    out += _filament_rules(snap, slots, level, lang)
    return out


def _process_rules(snap, slots, level, lang) -> list[Finding]:
    out: list[Finding] = []
    if not slots:
        return out
    rule_ids = sorted({rid for _, p in slots for rid, r in p.rules.items()
                       if r.target == Target.PROCESS and active(r, level)})
    first_profile = slots[0][1]
    for rid in rule_ids:
        per_slot = [(f, p, p.rules[rid]) for f, p in slots if active(p.rules.get(rid), level)]
        rule0 = per_slot[0][2]
        raw = snap.process.get(rule0.key)
        if raw is None:
            continue
        if rule0.kind == "enum_avoid":
            out += _enum_avoid(snap, per_slot, level, lang, raw)
            continue
        # plage la plus restrictive et slot qui l'impose
        lo, lo_src, hi, hi_src = None, None, None, None
        for f, p, r in per_slot:
            a, b = bounds(r, level, snap.printer)
            if a is not None and (lo is None or a > lo):
                lo, lo_src = a, (f, p, r)
            if b is not None and (hi is None or b < hi):
                hi, hi_src = b, (f, p, r)
        targets = [(None, raw)] + [(o.name, o.overrides[rule0.key]) for o in snap.objects if rule0.key in o.overrides]
        for obj_name, value in targets:
            cur = values.to_float(value)
            if cur is None:
                continue
            if lo is not None and hi is not None and lo > hi:
                if any(_propose(r, *bounds(r, level, snap.printer), cur, snap.printer) is not None for _, _, r in per_slot):
                    out.append(make_finding(rule0, lang, Target.PROCESS, value, None, obj=obj_name, fixable=False,
                                            severity=Severity.INFO, note=i18n.t(lang, "filament_conflict")))
                continue
            p = _propose(rule0, lo, hi, cur, snap.printer)
            if p is None:
                continue
            if p == MACHINE_LIMIT:
                out.append(make_finding(rule0, lang, Target.PROCESS, value, None, obj=obj_name, fixable=False,
                                        severity=Severity.INFO, note=i18n.t(lang, "machine_limit"), rule_id=rid))
                continue
            src = lo_src if (lo is not None and cur < lo) else hi_src
            f_src, p_src, r_src = src
            note = None
            if obj_name is not None:
                note = i18n.t(lang, "object_override_note")
            elif len(slots) > 1 and p_src.id != first_profile.id:
                note = i18n.t(lang, "limited_by", profile=p_src.label.get(lang) or p_src.label.get("en") or p_src.id, slot=f_src.slot)
            out.append(make_finding(r_src, lang, Target.PROCESS, value, values.format_number(p, r_src.decimals),
                                    obj=obj_name, note=note, fixable=obj_name is None, rule_id=rid))
    return out


def _enum_avoid(snap, per_slot, level, lang, raw) -> list[Finding]:
    out = []
    for f, p, r in per_slot:
        spec = r.levels[level.value]
        if values.first(raw) in spec.get("avoid", []):
            out.append(make_finding(r, lang, Target.PROCESS, raw, spec["propose"]))
            break
    return out


def _filament_rules(snap, slots, level, lang) -> list[Finding]:
    out: list[Finding] = []
    for f, p in slots:
        for rid, r in sorted(p.rules.items()):
            if r.target != Target.FILAMENT or not active(r, level):
                continue
            raw = f.config.get(r.key)
            cur = values.to_float(raw) if raw is not None else None
            if cur is None:
                continue
            lo, hi = bounds(r, level, snap.printer)
            prop = _propose(r, lo, hi, cur, snap.printer)
            if prop == MACHINE_LIMIT:
                out.append(make_finding(r, lang, Target.FILAMENT, raw, None, slot=f.slot, fixable=False,
                                        severity=Severity.INFO, note=i18n.t(lang, "machine_limit")))
            elif prop is not None:
                out.append(make_finding(r, lang, Target.FILAMENT, raw, values.format_number(prop, r.decimals),
                                        slot=f.slot))
    return out
