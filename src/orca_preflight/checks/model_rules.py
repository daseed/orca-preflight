"""Couche 3 : règles liées au modèle (model.json) × détecteurs géométriques, objet par objet."""
from __future__ import annotations

from typing import TYPE_CHECKING

from .. import i18n, values
from ..rules.loader import Rule, RuleSet
from ..types import Change, Correction, Finding, Level, ObjectInfo, Severity, Snapshot, Target
from .common import finding_id, rule_text

if TYPE_CHECKING:
    from ..types import Triangles

Fmt = dict[str, int]   # valeurs du titre du constat (« {angle} »)
GroupKey = tuple[str, tuple[str, int] | None]   # (règle, (objet, rang) s'il surcharge localement la règle)
Hit = tuple[Rule, ObjectInfo, Fmt]


def _instances(o: ObjectInfo) -> list[Triangles]:
    return [t for t in (o.triangles or []) if len(t)]



def _triggered(rule: Rule, o: ObjectInfo, snap: Snapshot) -> tuple[bool, Fmt]:
    """(déclenchée sur au moins une instance ?, valeurs du titre pour le pire cas)."""
    hits = [fmt for hit, fmt in (_triggered_one(rule, o, snap, t) for t in _instances(o)) if hit]
    if not hits:
        return False, {}
    return True, max(hits, key=lambda f: f.get("angle", 0))


def _triggered_one(rule: Rule, o: ObjectInfo, snap: Snapshot, tris: Triangles) -> tuple[bool, Fmt]:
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
                        title=i18n.t(lang, "model_unavailable"), reason="", key=None,
                        corrections=[], checked=False)]
    # Une règle déclenchée sur plusieurs objets donne UN constat : sa correction porte sur le Traitement, donc sur
    # tout le plateau (recette : un copier-coller crée un 2e objet de même nom). Un objet qui surcharge localement
    # une clé de la règle garde son propre constat, avec sa note.
    groups: dict[GroupKey, list[Hit]] = {}
    for i, o in enumerate(snap.objects):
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
            local = any(k in o.overrides for k in (*rule.condition, *(rule.correction or {})))
            # un objet à surcharge locale garde son constat, même si un autre objet porte le même nom
            groups.setdefault((rid, (o.name, i) if local else None), []).append((rule, o, fmt))
    out: list[Finding] = []
    for (rid, local), hits in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1] or ("", -1))):
        rule, o, _ = hits[0]
        fmt = max((f for _, _, f in hits), key=lambda f: f.get("angle", 0))
        names = _names([h[1].name for h in hits])
        fid = finding_id(rule.id, Target.PROCESS, None, names if local is None else f"{names}#{local[1]}")
        out.append(_finding(rule, o, fmt, lang, names, fid, snap.process))
    return out


def _names(names: list[str]) -> str:
    """« cube, tige ×2 » : noms dans l'ordre d'apparition, multiplicité si un nom revient."""
    counts: dict[str, int] = {}
    for n in names:
        counts[n] = counts.get(n, 0) + 1
    return ", ".join(n if c == 1 else f"{n} ×{c}" for n, c in counts.items())


def _finding(rule: Rule, o: ObjectInfo, fmt: Fmt, lang: str, label: str, fid: str,

             process: dict[str, str]) -> Finding:
    txt = rule_text(rule, lang)
    title = txt["title"].format(**fmt) if fmt else txt["title"].replace("{angle}", "?")
    overridden = [k for k in (rule.correction or {}) if k in o.overrides]
    corrections = [] if overridden else [Correction(Target.PROCESS, k, v) for k, v in (rule.correction or {}).items()]
    first_key = next(iter(rule.correction or {}), None)
    all_changes = [Change(k, _current(k, o, process), v) for k, v in (rule.correction or {}).items()]
    # valeur déjà bonne masquée ; si aucune ne diffère (règle éditée), tout plutôt que rien
    changes = [c for c in all_changes if not _same(c.current, c.proposed)] or all_changes
    return Finding(id=fid, rule_id=rule.id, severity=rule.severity,
                   title=title, reason=txt["reason"], key=first_key,
                   corrections=corrections, note=i18n.t(lang, "object_override_note") if overridden else None,
                   object_name=label, checked=rule.severity != Severity.INFO,
                   changes=changes)


def _same(a: str | None, b: str | None) -> bool:
    """« 5.0 » et « 5 » sont la même valeur."""
    fa, fb = values.to_float(a or ""), values.to_float(b or "")
    return a == b or (fa is not None and fa == fb)


def _current(key: str, o: ObjectInfo, process: dict[str, str]) -> str | None:
    """Valeur en vigueur pour l'objet : sa surcharge locale, sinon celle du Traitement."""
    raw = o.overrides.get(key, process.get(key))
    return None if raw is None else values.first(raw)

