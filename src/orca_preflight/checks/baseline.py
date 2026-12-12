"""Couche 1 : écart fort aux presets système d'origine, uniquement sur les règles marquées `baseline`."""
from __future__ import annotations

from .. import catalog, i18n, values
from ..profiles import select_profile
from ..rules.loader import Rule, RuleSet
from ..types import Finding, Level, Severity, Snapshot, Target
from .common import active, bounds, condition_met, make_finding, setting_key


def _deviates(cur: float, ref: float, tol: float) -> bool:
    if ref == 0:
        return cur != 0
    return abs(cur - ref) / abs(ref) > tol


def _in_range(rule: Rule, level: Level, printer: dict[str, str], v: float) -> bool:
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
                           if r.target == Target.PROCESS and r.baseline and active(r, level)
                           and condition_met(r, snap.process)})
        for rid in rule_ids:
            rules = [p.rules[rid] for _, p in slots if active(p.rules.get(rid), level)]
            r0 = rules[0]
            key = setting_key(r0)
            if (Target.PROCESS, None, key) in already:
                continue
            f = _compare(r0, rules, snap.process.get(key), snap.process_system.get(key), level, snap, lang,
                         Target.PROCESS, None)
            if f:
                out.append(f)

    for fs, p in slots:
        if not fs.system_config:
            continue
        for _, r in sorted(p.rules.items()):
            if r.target != Target.FILAMENT or not r.baseline or not active(r, level) \
                    or not condition_met(r, snap.process):
                continue
            key = setting_key(r)
            if (Target.FILAMENT, fs.slot, key) in already:
                continue
            f = _compare(r, [r], fs.config.get(key), fs.system_config.get(key), level, snap, lang,
                         Target.FILAMENT, fs.slot)
            if f:
                out.append(f)
    return out


def _compare(rule: Rule, rules: list[Rule], raw: str | None, raw_ref: str | None, level: Level, snap: Snapshot,
             lang: str, target: Target, slot: int | None) -> Finding | None:
    if raw is None or raw_ref is None:
        return None
    cur, ref = values.to_float(raw), values.to_float(raw_ref)
    if cur is None or ref is None or not _deviates(cur, ref, rule.baseline_tolerance):
        return None
    if not all(_in_range(r, level, snap.printer, ref) for r in rules):
        return None
    label = (catalog.display_label(rule.key, lang) if rule.key
             else rule.label.get(lang) or rule.label.get("en") or setting_key(rule))

    pct = round(abs(cur - ref) / abs(ref) * 100) if ref else 100
    # Information seule : la plage du niveau est la seule référence de correction (recette 2026-12-10).
    f = make_finding(rule, lang, target, raw, None, slot=slot, fixable=False, severity=Severity.INFO,
                     rule_id=f"baseline:{rule.id}",
                     title=i18n.t(lang, "baseline_title", label=label, pct=pct,
                                  cur=values.format_number(cur, rule.decimals),
                                  ref=values.format_number(ref, rule.decimals)),
                     reason=i18n.t(lang, "baseline_reason"))
    f.changes = []
    return f
