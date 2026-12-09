"""Chargement des profils de vérification (JSON), résolution de `extends`, calque utilisateur.

À l'exécution le chargement est tolérant : une règle incomplète est ignorée et journalisée.
La validation stricte par schéma est faite par les tests (tests/test_rules_data.py)."""
from __future__ import annotations

import copy
import json
import os
import sys
from dataclasses import dataclass, field
from importlib import resources
from typing import Any

from ..types import Severity, Target

LEVEL_IDS = ("standard", "hq", "uhq")
DEFAULT_BASELINE_TOLERANCE = 0.4


def _log(*a) -> None:
    print("[preflight]", *a, file=sys.stderr, flush=True)


@dataclass
class Rule:
    id: str
    target: Target | None
    key: str | None
    kind: str
    levels: dict[str, dict]
    severity: Severity
    enabled: bool = True
    baseline: bool = False
    baseline_tolerance: float = DEFAULT_BASELINE_TOLERANCE
    decimals: int = 0
    label: dict[str, str] = field(default_factory=dict)
    text: dict[str, dict[str, str]] = field(default_factory=dict)
    detector: str | None = None
    params: dict[str, Any] = field(default_factory=dict)
    correction: dict[str, str] | None = None
    condition: dict[str, list[str]] = field(default_factory=dict)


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


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _rule_from_raw(rule_id: str, raw: dict, model: bool = False) -> Rule | None:
    try:
        if model:
            levels = {lv: {} for lv in raw["levels"]}
            return Rule(id=rule_id, target=Target.PROCESS, key=None, kind="model", levels=levels,
                        severity=Severity(raw["severity"]), enabled=raw.get("enabled", True),
                        label=raw["label"], text=raw["text"], detector=raw["detector"],
                        params=dict(raw.get("params", {})), correction=dict(raw["correction"]),
                        condition={k: list(v) for k, v in raw.get("condition", {}).items()})
        return Rule(id=rule_id, target=Target(raw["target"]), key=raw["key"], kind=raw["kind"],
                    levels=copy.deepcopy(raw.get("levels", {})), severity=Severity(raw["severity"]),
                    enabled=raw.get("enabled", True), baseline=raw.get("baseline", False),
                    baseline_tolerance=raw.get("baseline_tolerance", DEFAULT_BASELINE_TOLERANCE),
                    decimals=raw.get("decimals", 0), label=raw["label"], text=raw["text"])
    except (KeyError, ValueError, TypeError) as exc:
        _log(f"règle ignorée {rule_id!r} : {exc!r}")
        return None


def _read_json(path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _data_root(data_dir: str | None):
    if data_dir:
        from pathlib import Path
        return Path(data_dir)
    return resources.files("orca_preflight.rules") / "data"


def _load_raw(data_dir: str | None) -> tuple[dict[str, dict], dict[str, dict]]:
    root = _data_root(data_dir)
    profiles = {}
    for p in sorted((root / "filaments").iterdir(), key=lambda x: x.name):
        if p.name.endswith(".json"):
            d = _read_json(p)
            profiles[d["id"]] = d
    model = _read_json(root / "model.json").get("rules", {})
    return profiles, model


def _chain(pid: str, raw: dict[str, dict]) -> list[str]:
    chain, cur = [], pid
    while cur:
        if cur in chain:
            raise ValueError(f"cycle d'héritage : {' -> '.join(chain + [cur])}")
        if cur not in raw:
            raise ValueError(f"profil parent inconnu : {cur!r} (depuis {pid!r})")
        chain.append(cur)
        cur = raw[cur].get("extends")
    return chain


def _resolved_raw_rules(pid: str, raw: dict[str, dict]) -> dict[str, dict]:
    merged: dict[str, dict] = {}
    for anc in reversed(_chain(pid, raw)):
        for rid, r in raw[anc].get("rules", {}).items():
            merged[rid] = deep_merge(merged.get(rid, {}), r)
    return merged


_BASE_CACHE: dict[str | None, RuleSet] = {}


def load_ruleset(overlay: dict | None = None, data_dir: str | None = None) -> RuleSet:
    raw_profiles, raw_model = _load_raw(data_dir)
    overlay = overlay or {}
    ov_profiles = overlay.get("profiles", {}) or {}
    for pid in ov_profiles:
        if pid not in raw_profiles:
            _log(f"calque : profil inconnu ignoré {pid!r}")

    profiles: dict[str, Profile] = {}
    for pid, d in raw_profiles.items():
        chain = _chain(pid, raw_profiles)
        rules_raw = _resolved_raw_rules(pid, raw_profiles)
        for rid, ov in (ov_profiles.get(pid, {}) or {}).get("rules", {}).items():
            if rid not in rules_raw:
                _log(f"calque : règle inconnue ignorée {pid}/{rid}")
                continue
            rules_raw[rid] = deep_merge(rules_raw[rid], _overlay_fields(ov))
        rules = {rid: r for rid, r in ((rid, _rule_from_raw(rid, rr)) for rid, rr in rules_raw.items()) if r}
        profiles[pid] = Profile(id=pid, label=d["label"], extends=d.get("extends"),
                                match={k: list(v) for k, v in d.get("match", {}).items()},
                                rules=rules, chain=chain, own_rule_ids=set(d.get("rules", {})))

    model_raw = copy.deepcopy(raw_model)
    for rid, ov in (overlay.get("model", {}) or {}).items():
        if rid not in model_raw:
            _log(f"calque : règle modèle inconnue ignorée {rid!r}")
            continue
        model_raw[rid] = deep_merge(model_raw[rid], _overlay_fields(ov, model=True))
    model_rules = {rid: r for rid, r in ((rid, _rule_from_raw(rid, rr, model=True)) for rid, rr in model_raw.items()) if r}

    rs = RuleSet(profiles=profiles, model_rules=model_rules)
    if not overlay:
        _BASE_CACHE[data_dir] = rs
    return rs


def _overlay_fields(ov: dict, model: bool = False) -> dict:
    allowed = {"levels", "severity", "enabled"} | ({"params"} if model else set())
    return {k: v for k, v in (ov or {}).items() if k in allowed}


def base_ruleset(data_dir: str | None = None) -> RuleSet:
    if data_dir not in _BASE_CACHE:
        load_ruleset(None, data_dir)
    return _BASE_CACHE[data_dir]


def base_rule(profile_id: str, rule_id: str) -> Rule:
    return base_ruleset().profiles[profile_id].rules[rule_id]


def validate_overlay(overlay: dict, ruleset: RuleSet) -> dict[str, str]:
    """Erreurs par cellule ("profil/règle/niveau" ou ".../severity") ; dict vide si le calque est valide.
    Les bornes sont contrôlées après fusion avec les valeurs de `ruleset` (règles de base)."""
    errors: dict[str, str] = {}
    for pid, pov in (overlay.get("profiles", {}) or {}).items():
        prof = ruleset.profiles.get(pid)
        if not prof:
            continue
        for rid, rov in (pov or {}).get("rules", {}).items():
            rule = prof.rules.get(rid)
            if not rule:
                continue
            _validate_rule_overlay(f"{pid}/{rid}", rule, rov or {}, errors)
    for rid, rov in (overlay.get("model", {}) or {}).items():
        rule = ruleset.model_rules.get(rid)
        if rule:
            _validate_rule_overlay(f"model/{rid}", rule, rov or {}, errors)
    return errors


def _validate_rule_overlay(prefix: str, rule: Rule, rov: dict, errors: dict[str, str]) -> None:
    if "severity" in rov and rov["severity"] not in {s.value for s in Severity}:
        errors[f"{prefix}/severity"] = "gravité inconnue"
    if "enabled" in rov and not isinstance(rov["enabled"], bool):
        errors[f"{prefix}/enabled"] = "valeur booléenne attendue"
    for lv, b in (rov.get("levels") or {}).items():
        cell = f"{prefix}/{lv}"
        if lv not in LEVEL_IDS or not isinstance(b, dict):
            errors[cell] = "niveau inconnu"
            continue
        merged = {**rule.levels.get(lv, {}), **b}
        lo, hi = merged.get("min"), merged.get("max")
        for v in (lo, hi):
            if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0):
                errors[cell] = "valeur positive attendue"
        if cell not in errors and lo is not None and hi is not None and lo > hi:
            errors[cell] = "min supérieur à max"
    for k, v in (rov.get("params") or {}).items():
        if not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0:
            errors[f"{prefix}/params/{k}"] = "valeur positive attendue"
