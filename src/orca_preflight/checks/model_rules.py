"""Couche 3 : règles liées au modèle (model.json) × détecteurs géométriques, objet par objet."""
from __future__ import annotations

from .. import i18n
from ..rules.loader import Rule, RuleSet
from ..types import Correction, Finding, Level, ObjectInfo, Severity, Snapshot, Target
from .common import finding_id, rule_text


def _instances(o: ObjectInfo) -> list:
    t = o.triangles
    if t is None:
        return []
    return [x for x in (t if isinstance(t, list) else [t]) if len(x)]


def _triggered(rule: Rule, o: ObjectInfo, snap: Snapshot) -> tuple[bool, dict]:
    """(déclenchée sur au moins une instance ?, valeurs du titre pour le pire cas)."""
    hits = [fmt for hit, fmt in (_triggered_one(rule, o, snap, t) for t in _instances(o)) if hit]
    if not hits:
        return False, {}
    return True, max(hits, key=lambda f: f.get("angle", 0))


def _triggered_one(rule: Rule, o: ObjectInfo, snap: Snapshot, tris) -> tuple[bool, dict]:
    from . import geometry   # import tardif : numpy n'est requis que si des objets sont analysés
    p = rule.params
    if rule.detector == "overhang":
        if o.support_painted or o.has_support_enforcer:
            return False, {}
        try:
            thr = float(o.overrides.get("support_threshold_angle", snap.process.get("support_threshold_angle", "0")))
        except ValueError:
            thr = 0.0
        area, angle = geometry.overhang(tris, thr or p.get("default_threshold_deg", 30), p.get("bed_tolerance_mm", 0.1))
        return area >= p.get("min_area_mm2", 25), {"angle": round(angle)}
    if rule.detector == "contact_area":
        return geometry.contact_area(tris, p.get("bed_tolerance_mm", 0.1)) < p.get("max_contact_mm2", 150), {}
    if rule.detector == "slenderness":
        return geometry.slenderness(tris) > p.get("ratio", 5), {}
    if rule.detector == "flat_top":
        return geometry.flat_top_area(tris) > p.get("min_area_mm2", 400), {}
    return False, {}


def check_model(snap: Snapshot, ruleset: RuleSet, level: Level, lang: str) -> list[Finding]:
    if not snap.objects:
        return []
    if not snap.numpy_available:
        return [Finding(id="model_unavailable|process||", rule_id="model_unavailable", severity=Severity.INFO,
                        title=i18n.t(lang, "model_unavailable"), reason="", key=None, current=None, proposed=None,
                        corrections=[], checked=False)]
    out: list[Finding] = []
    for o in snap.objects:
        if not _instances(o):
            continue
        for rid, rule in sorted(ruleset.model_rules.items()):
            if not rule.enabled or level.value not in rule.levels:
                continue
            effective = {k: o.overrides.get(k, snap.process.get(k)) for k in rule.condition}
            if not all(effective[k] in allowed for k, allowed in rule.condition.items()):
                continue
            hit, fmt = _triggered(rule, o, snap)
            if not hit:
                continue
            out.append(_finding(rule, o, fmt, lang))
    return out


def _finding(rule: Rule, o: ObjectInfo, fmt: dict, lang: str) -> Finding:
    txt = rule_text(rule, lang)
    title = txt["title"].format(**fmt) if fmt else txt["title"].replace("{angle}", "?")
    overridden = [k for k in (rule.correction or {}) if k in o.overrides]
    corrections = [] if overridden else [Correction(Target.PROCESS, k, v) for k, v in (rule.correction or {}).items()]
    first_key, first_val = next(iter((rule.correction or {}).items()), (None, None))
    cond_key = next(iter(rule.condition), None)
    return Finding(id=finding_id(rule.id, Target.PROCESS, None, o.name), rule_id=rule.id, severity=rule.severity,
                   title=title, reason=txt["reason"], key=first_key,
                   current=o.overrides.get(cond_key) if cond_key in o.overrides else None,
                   proposed=", ".join(f"{k}={v}" for k, v in (rule.correction or {}).items()),
                   corrections=corrections, note=i18n.t(lang, "object_override_note") if overridden else None,
                   object_name=o.name, checked=rule.severity != Severity.INFO)

