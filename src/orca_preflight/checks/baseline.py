"""Couche 1 : écart fort aux presets système d'origine, uniquement sur les règles marquées `baseline`."""
from __future__ import annotations

from .. import i18n, values
from ..profiles import select_profile
from ..rules.loader import RuleSet
from ..types import Finding, Level, Severity, Snapshot, Target
from .common import active, bounds, make_finding


def _deviates(cur: float, ref: float, tol: float) -> bool:
    if ref == 0:
        return cur != 0
    return abs(cur - ref) / abs(ref) > tol


def _in_range(rule, level, printer, v: float) -> bool:
    lo, hi = bounds(rule, level, printer)
    return (lo is None or v >= lo) and (hi is None or v <= hi)


def check_baseline(snap: Snapshot, ruleset: RuleSet, level: Level, lang: str,
                   already: set[tuple[Target, int | None, str]] | None = None) -> list[Finding]:
    already = already or set()
    out: list[Finding] = []
    slots = [(f, select_profile(f, ruleset)) for f in snap.filaments]
    if not slots:
        return out

    # process : comparé au preset système du Traitement ; la règle doit être compatible avec tous les slots
    if snap.process_system:
        rule_ids = sorted({rid for _, p in slots for rid, r in p.rules.items()
                           if r.target == Target.PROCESS and r.baseline and active(r, level)})
        for rid in rule_ids:
            rules = [p.rules[rid] for _, p in slots if active(p.rules.get(rid), level)]
            r0 = rules[0]
            if (Target.PROCESS, None, r0.key) in already:
                continue
            f = _compare(r0, rules, snap.process.get(r0.key), snap.process_system.get(r0.key), level, snap, lang,
                         Target.PROCESS, None)
            if f:
                out.append(f)

    for fs, p in slots:
        if not fs.system_config:
            continue
        for rid, r in sorted(p.rules.items()):
            if r.target != Target.FILAMENT or not r.baseline or not active(r, level):
                continue
            if (Target.FILAMENT, fs.slot, r.key) in already:
                continue
            f = _compare(r, [r], fs.config.get(r.key), fs.system_config.get(r.key), level, snap, lang,
                         Target.FILAMENT, fs.slot)
            if f:
                out.append(f)
    return out


def _compare(rule, rules, raw, raw_ref, level, snap, lang, target, slot) -> Finding | None:
    if raw is None or raw_ref is None:
        return None
    cur, ref = values.to_float(raw), values.to_float(raw_ref)
    if cur is None or ref is None or not _deviates(cur, ref, rule.baseline_tolerance):
        return None
    if not all(_in_range(r, level, snap.printer, ref) for r in rules):
        return None
    label = rule.label.get(lang) or rule.label.get("en") or rule.key
    pct = round(abs(cur - ref) / abs(ref) * 100) if ref else 100
    # Information seule : la plage du niveau est la seule référence de correction (recette 2026-12-10).
    f = make_finding(rule, lang, target, raw, None, slot=slot, fixable=False, severity=Severity.INFO,
                     rule_id=f"baseline:{rule.id}",
                     title=i18n.t(lang, "baseline_title", label=label, pct=pct,
                                  cur=values.format_number(cur, rule.decimals),
                                  ref=values.format_number(ref, rule.decimals)),
                     reason=i18n.t(lang, "baseline_reason"))
    f.current, f.changes = None, []
    return f
