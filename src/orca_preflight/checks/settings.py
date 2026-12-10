"""Couche 2 : plages par niveau des profils de vérification (règles process et filament)."""
from __future__ import annotations

import math
from typing import Final, Literal

from .. import i18n, values
from ..profiles import select_profile
from ..rules.loader import Profile, Rule, RuleSet
from ..types import FilamentSlot, Finding, Level, Severity, Snapshot, Target
from .common import SHELL_KINDS, SHELL_THICKNESS, active, bounds, condition_met, machine_cap, make_finding, setting_key, shell_layers

MACHINE_LIMIT: Final = "machine_limit"   # proposition impossible : plafond machine sous le minimum

Slots = list[tuple[FilamentSlot, Profile]]
SlotRule = tuple[FilamentSlot, Profile, Rule]


def _propose(rule: Rule, lo: float | None, hi: float | None, cur: float,
             printer: dict[str, str]) -> float | Literal["machine_limit"] | None:
    """Valeur proposée si `cur` est hors [lo, hi] (borne la plus proche, arrondie vers l'intérieur de la plage,
    plafonnée machine), MACHINE_LIMIT si le plafond machine empêche d'atteindre la plage, sinon None."""
    q = 10 ** rule.decimals
    if lo is not None and cur < lo:
        p = math.ceil(lo * q - 1e-9) / q
    elif hi is not None and cur > hi:
        p = math.floor(hi * q + 1e-9) / q
    else:
        return None
    cap = machine_cap(setting_key(rule), printer)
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


def _process_rules(snap: Snapshot, slots: Slots, level: Level, lang: str) -> list[Finding]:
    out: list[Finding] = []
    if not slots:
        return out
    rule_ids = sorted({rid for _, p in slots for rid, r in p.rules.items()
                       if r.target == Target.PROCESS and active(r, level) and condition_met(r, snap.process)})
    first_profile = slots[0][1]
    for rid in rule_ids:
        per_slot = [(f, p, p.rules[rid]) for f, p in slots if active(p.rules.get(rid), level)]
        rule0 = per_slot[0][2]
        key = setting_key(rule0)
        raw = snap.process.get(key)
        if raw is None:
            continue
        if rule0.kind == "enum_avoid":
            out += _enum_avoid(per_slot, level, lang, raw)
            continue
        # plage la plus restrictive et slot qui l'impose
        lo: float | None = None
        hi: float | None = None
        lo_src: SlotRule | None = None
        hi_src: SlotRule | None = None
        for f, p, r in per_slot:
            a, b = bounds(r, level, snap.printer)
            if a is not None and (lo is None or a > lo):
                lo, lo_src = a, (f, p, r)
            if b is not None and (hi is None or b < hi):
                hi, hi_src = b, (f, p, r)
        if rule0.kind in SHELL_KINDS:
            out += _shell(rule0, rid, lo, snap, lang)
            continue
        targets: list[tuple[str | None, str]] = [(None, raw)]
        targets += [(o.name, o.overrides[key]) for o in snap.objects if key in o.overrides]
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
            assert src is not None   # une proposition suppose une borne franchie, donc sa source
            f_src, p_src, r_src = src
            note = None
            if obj_name is not None:
                note = i18n.t(lang, "object_override_note")
            elif len(slots) > 1 and p_src.id != first_profile.id:
                note = i18n.t(lang, "limited_by", profile=p_src.label.get(lang) or p_src.label.get("en") or p_src.id, slot=f_src.slot)
            out.append(make_finding(r_src, lang, Target.PROCESS, value, values.format_number(p, r_src.decimals),
                                    obj=obj_name, note=note, fixable=obj_name is None, rule_id=rid))
    return out


def _enum_avoid(per_slot: list[SlotRule], level: Level, lang: str, raw: str) -> list[Finding]:
    out: list[Finding] = []
    for _, _, r in per_slot:
        spec = r.levels[level.value]
        if values.first(raw) in spec.get("avoid", []):
            out.append(make_finding(r, lang, Target.PROCESS, raw, spec["propose"]))
            break
    return out


def _filament_rules(snap: Snapshot, slots: Slots, level: Level, lang: str) -> list[Finding]:
    out: list[Finding] = []
    for f, p in slots:
        for _, r in sorted(p.rules.items()):
            if r.target != Target.FILAMENT or not active(r, level) or not condition_met(r, snap.process):
                continue
            raw = f.config.get(setting_key(r))
            cur = values.to_float(raw) if raw is not None else None
            if raw is None or cur is None:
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


def _shell(rule: Rule, rid: str, lo: float | None, snap: Snapshot, lang: str) -> list[Finding]:
    """Couches pleines (dessus / dessous) réellement imprimées : max(couches, ⌈épaisseur minimale / hauteur de
    couche⌉). Le minimum du niveau est une épaisseur en mm (« shell_thickness ») ou un nombre de couches
    (« shell_layers ») ; on propose le nombre de couches qui l'atteint. Contrôlé pour le Traitement puis pour chaque
    objet qui surcharge l'un des trois réglages."""
    out: list[Finding] = []
    if lo is None:
        return out
    key = setting_key(rule)
    deps = (key, SHELL_THICKNESS[key], "layer_height")
    targets: list[tuple[str | None, dict[str, str]]] = [(None, {})]
    targets += [(o.name, o.overrides) for o in snap.objects if any(k in o.overrides for k in deps)]
    for obj_name, ov in targets:
        raw = ov.get(key, snap.process.get(key))
        layers, thick, lh = (values.to_float(ov.get(k, snap.process.get(k, ""))) for k in deps)
        if raw is None or layers is None or lh is None or lh <= 0:
            continue
        in_mm = rule.kind == "shell_thickness"
        eff = shell_layers(layers, thick, lh)
        if (eff * lh if in_mm else eff) >= lo - 1e-9:
            continue
        need = math.ceil((lo / lh if in_mm else lo) - 1e-9)
        out.append(make_finding(rule, lang, Target.PROCESS, raw, str(need), obj=obj_name,
                                note=i18n.t(lang, "object_override_note") if obj_name else None,
                                fixable=obj_name is None, rule_id=rid))
    return out
