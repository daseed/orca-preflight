"""Chargement des profils de vérification (JSON), résolution de `extends`, calque utilisateur.

À l'exécution le chargement est tolérant : une règle incomplète est ignorée et journalisée.
La validation stricte par schéma est faite par les tests (tests/test_rules_data.py)."""
from __future__ import annotations

import copy
import json
import math
import sys
from dataclasses import dataclass, field
from importlib import resources
from importlib.resources.abc import Traversable
from typing import Any, TypeGuard, cast

from .. import languages
from ..types import JSONObject, Severity, Target, as_object, is_object

LEVEL_IDS = ("standard", "hq", "uhq")
DEFAULT_BASELINE_TOLERANCE = 0.4


def _log(*a: object) -> None:
    print("[preflight]", *a, file=sys.stderr, flush=True)


@dataclass
class Rule:
    id: str
    target: Target | None
    key: str | None
    kind: str
    levels: dict[str, JSONObject]
    severity: Severity
    enabled: bool = True
    baseline: bool = False
    baseline_tolerance: float = DEFAULT_BASELINE_TOLERANCE
    decimals: int = 0
    label: dict[str, str] = field(default_factory=dict[str, str])
    text: dict[str, dict[str, str]] = field(default_factory=dict[str, dict[str, str]])
    detector: str | None = None
    params: dict[str, Any] = field(default_factory=dict[str, Any])
    correction: dict[str, str] | None = None
    condition: dict[str, list[str]] = field(default_factory=dict[str, list[str]])
    percent: bool = False   # valeurs en % (« 15% ») : bornes et proposition en %
    custom: bool = False    # règle perso (ajoutée par l'utilisateur, non validée par des sources)


@dataclass
class Profile:
    id: str
    label: dict[str, str]
    extends: str | None
    match: dict[str, list[str]]
    rules: dict[str, Rule]
    chain: list[str]
    own_rule_ids: set[str]


@dataclass
class RuleSet:
    profiles: dict[str, Profile]
    model_rules: dict[str, Rule]


def deep_merge(base: JSONObject, over: JSONObject) -> JSONObject:
    out = copy.deepcopy(base)
    for k, v in over.items():
        cur = out.get(k)
        if is_object(v) and is_object(cur):
            out[k] = deep_merge(cur, v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _rule_from_raw(rule_id: str, raw: JSONObject, model: bool = False) -> Rule | None:
    try:
        if model:
            levels: dict[str, JSONObject] = {lv: {} for lv in raw["levels"]}
            return Rule(id=rule_id, target=Target.PROCESS, key=None, kind="model", levels=levels,
                        severity=Severity(raw["severity"]), enabled=raw.get("enabled", True),
                        label=dict(raw.get("label", {})), text=dict(raw.get("text", {})), detector=raw["detector"],
                        params=dict(raw.get("params", {})), correction=dict(raw["correction"]),
                        condition={k: list(v) for k, v in raw.get("condition", {}).items()})
        return Rule(id=rule_id, target=Target(raw["target"]), key=raw["key"], kind=raw["kind"],
                    levels=copy.deepcopy(raw.get("levels", {})), severity=Severity(raw["severity"]),
                    enabled=raw.get("enabled", True), baseline=raw.get("baseline", False),
                    baseline_tolerance=raw.get("baseline_tolerance", DEFAULT_BASELINE_TOLERANCE),
                    decimals=raw.get("decimals", 0), label=dict(raw.get("label", {})),
                    text=dict(raw.get("text", {})),
                    condition={k: list(v) for k, v in raw.get("condition", {}).items()},
                    percent=bool(raw.get("percent", False)), custom=bool(raw.get("custom", False)))
    except (KeyError, ValueError, TypeError) as exc:
        _log(f"règle ignorée {rule_id!r} : {exc!r}")
        return None


def _read_json(path: Traversable) -> JSONObject:
    return as_object(json.loads(path.read_text(encoding="utf-8")))


def _data_root(data_dir: str | None) -> Traversable:
    if data_dir:
        from pathlib import Path
        return Path(data_dir)
    return resources.files("orca_preflight.rules") / "data"


def _load_raw(data_dir: str | None) -> tuple[dict[str, JSONObject], dict[str, JSONObject]]:
    root = _data_root(data_dir)
    profiles: dict[str, JSONObject] = {}
    for p in sorted((root / "filaments").iterdir(), key=lambda x: x.name):
        if p.name.endswith(".json"):
            d = _read_json(p)
            profiles[d["id"]] = d
    model = as_object(_read_json(root / "model.json").get("rules"))
    return profiles, {rid: as_object(r) for rid, r in model.items()}


def _chain(pid: str, raw: dict[str, JSONObject]) -> list[str]:
    chain: list[str] = []
    cur: str | None = pid
    while cur:
        if cur in chain:
            raise ValueError(f"cycle d'héritage : {' -> '.join(chain + [cur])}")
        if cur not in raw:
            raise ValueError(f"profil parent inconnu : {cur!r} (depuis {pid!r})")
        chain.append(cur)
        cur = raw[cur].get("extends")
    return chain


def _resolved_raw_rules(chain: list[str], raw: dict[str, JSONObject]) -> dict[str, JSONObject]:
    merged: dict[str, JSONObject] = {}
    for anc in reversed(chain):
        for rid, r in as_object(raw[anc].get("rules")).items():
            merged[rid] = deep_merge(merged.get(rid, {}), as_object(r))
    return merged


def _is_num(v: object) -> TypeGuard[int | float]:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _is_str_list(v: object) -> TypeGuard[list[str]]:
    return isinstance(v, list) and all(isinstance(x, str) for x in cast(list[object], v))


def _clean_bounds(b: object, allow_negative: bool = False) -> JSONObject | None:
    if not is_object(b):
        return None
    out: JSONObject = {}
    for k in ("min", "max"):
        if k in b:
            v = b[k]
            if not _is_num(v) or (v < 0 and not allow_negative):
                return None
            out[k] = v
    if "expect" in b:
        if not isinstance(b["expect"], str):
            return None
        out["expect"] = b["expect"]
    if "avoid" in b:
        avoid = b["avoid"]
        if not _is_str_list(avoid):
            return None
        out["avoid"] = list(avoid)
    if "propose" in b:
        if not isinstance(b["propose"], str):
            return None
        out["propose"] = b["propose"]
    return out


def _sanitize_overlay(where: str, ov: object, model: bool = False) -> JSONObject:
    """Ne garde que les champs de calque valides ; journalise et ignore les autres."""
    if not is_object(ov):
        if ov is not None:
            _log(f"calque : entrée ignorée {where} (objet attendu)")
        return {}
    out: JSONObject = {}
    if "severity" in ov:
        if ov["severity"] in {x.value for x in Severity}:
            out["severity"] = ov["severity"]
        else:
            _log(f"calque : gravité ignorée {where}")
    if "enabled" in ov:
        if isinstance(ov["enabled"], bool):
            out["enabled"] = ov["enabled"]
        else:
            _log(f"calque : activation ignorée {where}")
    if "levels" in ov:
        ov_levels = ov["levels"]
        if model or not is_object(ov_levels):
            _log(f"calque : niveaux ignorés {where}")
        else:
            clean: JSONObject = {}
            for lv, b in ov_levels.items():
                cb = _clean_bounds(b) if lv in LEVEL_IDS else None
                if cb is None:
                    _log(f"calque : niveau ignoré {where}/{lv}")
                else:
                    clean[lv] = cb
            if clean:
                out["levels"] = clean
    if model and "params" in ov:
        params = as_object(ov["params"])
        clean_params = {k: v for k, v in params.items() if _is_num(v) and v >= 0}
        if len(clean_params) != len(params) or not is_object(ov["params"]):
            _log(f"calque : paramètres ignorés {where}")
        if clean_params:
            out["params"] = clean_params
    return out


def _profile_label(pid: str, raw: JSONObject) -> dict[str, str]:
    out = {k: v for k, v in as_object(raw.get("label")).items() if isinstance(v, str)}
    for code in languages.available():
        name = as_object(languages.raw(code).get("profiles")).get(pid)
        if isinstance(name, str) and name:
            out[code] = name
    return out


def _localize(rule: Rule, scopes: list[str]) -> None:
    """Textes de la règle dans toutes les langues livrées : pour chaque champ, le premier profil de la chaîne
    (`scopes`, du plus précis au plus général) qui le définit ; un texte écrit dans le JSON de règle sert de base."""
    for code in languages.available():
        entries = [as_object(as_object(as_object(languages.raw(code).get("rules")).get(s)).get(rule.id))
                   for s in scopes]

        def pick(field: str) -> str | None:
            return next((v for e in entries if isinstance(v := e.get(field), str) and v), None)

        label = pick("label")
        if label:
            rule.label[code] = label
        base = rule.text.get(code, {})
        title, reason = pick("title") or base.get("title"), pick("reason") or base.get("reason")
        if title and reason:
            rule.text[code] = {"title": title, "reason": reason}


_BASE_CACHE: dict[str | None, RuleSet] = {}


def load_ruleset(overlay: JSONObject | None = None, data_dir: str | None = None, strict: bool = False) -> RuleSet:
    """Charge les règles livrées puis applique le calque utilisateur. Renvoie toujours un objet neuf.

    strict=False (exécution) : un profil à l'héritage cassé est ignoré et journalisé.
    strict=True (tests) : lève ValueError."""
    raw_profiles, raw_model = _load_raw(data_dir)
    overlay = as_object(overlay)
    ov_profiles = as_object(overlay.get("profiles"))
    for pid in ov_profiles:
        if pid not in raw_profiles:
            _log(f"calque : profil inconnu ignoré {pid!r}")

    profiles: dict[str, Profile] = {}
    for pid, d in raw_profiles.items():
        try:
            chain = _chain(pid, raw_profiles)
        except ValueError as exc:
            if strict:
                raise
            _log(f"profil ignoré {pid!r} : {exc}")
            continue
        base_raw = _resolved_raw_rules(chain, raw_profiles)
        rules_raw = copy.deepcopy(base_raw)
        for rid, ov in as_object(as_object(ov_profiles.get(pid)).get("rules")).items():
            if rid not in rules_raw:
                _log(f"calque : règle inconnue ignorée {pid}/{rid}")
                continue
            rules_raw[rid] = deep_merge(rules_raw[rid], _sanitize_overlay(f"{pid}/{rid}", ov))
        rules: dict[str, Rule] = {}
        for rid, rr in rules_raw.items():
            r = _rule_from_raw(rid, rr) or (_rule_from_raw(rid, base_raw[rid]) if rr != base_raw[rid] else None)
            if r:
                rules[rid] = r
        for r in rules.values():
            _localize(r, chain)
        profiles[pid] = Profile(id=pid, label=_profile_label(pid, d), extends=d.get("extends"),
                                match={k: list(v) for k, v in as_object(d.get("match")).items()},
                                rules=rules, chain=chain, own_rule_ids=set(as_object(d.get("rules"))))

    model_raw = copy.deepcopy(raw_model)
    for rid, ov in as_object(overlay.get("model")).items():
        if rid not in model_raw:
            _log(f"calque : règle modèle inconnue ignorée {rid!r}")
            continue
        model_raw[rid] = deep_merge(model_raw[rid], _sanitize_overlay(f"model/{rid}", ov, model=True))
    model_rules: dict[str, Rule] = {}
    for rid, rr in model_raw.items():
        r = _rule_from_raw(rid, rr, model=True) or _rule_from_raw(rid, raw_model[rid], model=True)
        if r:
            _localize(r, ["model"])
            model_rules[rid] = r

    rs = RuleSet(profiles=profiles, model_rules=model_rules)
    if not overlay:
        _BASE_CACHE[data_dir] = copy.deepcopy(rs)
    return rs


def base_ruleset(data_dir: str | None = None) -> RuleSet:
    if data_dir not in _BASE_CACHE:
        load_ruleset(None, data_dir)
    return copy.deepcopy(_BASE_CACHE[data_dir])


def base_rule(profile_id: str, rule_id: str) -> Rule:
    if None not in _BASE_CACHE:
        load_ruleset()
    return copy.deepcopy(_BASE_CACHE[None].profiles[profile_id].rules[rule_id])


def validate_overlay(overlay: JSONObject, ruleset: RuleSet) -> dict[str, str]:
    """Codes d'erreur par cellule ("profil/règle/niveau", ".../severity", ".../levels") ; dict vide si valide.
    Les codes se traduisent par la section « validation » des fichiers de langue (i18n.validation).
    Les bornes sont contrôlées après fusion avec les valeurs de `ruleset`."""
    errors: dict[str, str] = {}
    overlay = as_object(overlay)
    for pid, pov in as_object(overlay.get("profiles")).items():
        prof = ruleset.profiles.get(pid)
        if not prof:
            continue
        for rid, rov in as_object(as_object(pov).get("rules")).items():
            rule = prof.rules.get(rid)
            if rule:
                _validate_rule_overlay(f"{pid}/{rid}", rule, as_object(rov), errors)
    for rid, rov in as_object(overlay.get("model")).items():
        rule = ruleset.model_rules.get(rid)
        if rule:
            _validate_rule_overlay(f"model/{rid}", rule, as_object(rov), errors, model=True)
    return errors


def _validate_rule_overlay(prefix: str, rule: Rule, rov: JSONObject, errors: dict[str, str],
                           model: bool = False) -> None:
    if "severity" in rov and rov["severity"] not in {s.value for s in Severity}:
        errors[f"{prefix}/severity"] = "unknown_severity"
    if "enabled" in rov and not isinstance(rov["enabled"], bool):
        errors[f"{prefix}/enabled"] = "bool_expected"
    if "levels" in rov and (model or not is_object(rov["levels"])):
        errors[f"{prefix}/levels"] = "levels_locked" if model else "levels_format"
    else:
        for lv, b in as_object(rov.get("levels")).items():
            cell = f"{prefix}/{lv}"
            if lv not in LEVEL_IDS or not is_object(b):
                errors[cell] = "unknown_level"
                continue
            merged = {**rule.levels.get(lv, {}), **b}
            lo, hi = merged.get("min"), merged.get("max")
            if not all(v is None or (_is_num(v) and v >= 0) for v in (lo, hi)):
                errors[cell] = "positive_expected"
                continue
            if rule.kind == "nozzle_ratio" and any(v is not None and v > 1 for v in (lo, hi)):
                errors[cell] = "nozzle_fraction"
            elif lo is not None and hi is not None and lo > hi:
                errors[cell] = "min_gt_max"
    for k, v in as_object(rov.get("params")).items():

        if not _is_num(v) or v < 0:
            errors[f"{prefix}/params/{k}"] = "positive_expected"
