"""Chargement des profils de vérification (JSON), résolution de `extends`, calque utilisateur.

À l'exécution le chargement est tolérant : une règle incomplète est ignorée et journalisée.
La validation stricte par schéma est faite par les tests (tests/test_rules_data.py)."""
from __future__ import annotations

import copy
import json
import math
import os
import sys
from dataclasses import dataclass, field
from importlib import resources
from typing import Any

from .. import languages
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
                        label=dict(raw.get("label", {})), text=dict(raw.get("text", {})), detector=raw["detector"],
                        params=dict(raw.get("params", {})), correction=dict(raw["correction"]),
                        condition={k: list(v) for k, v in raw.get("condition", {}).items()})
        return Rule(id=rule_id, target=Target(raw["target"]), key=raw["key"], kind=raw["kind"],
                    levels=copy.deepcopy(raw.get("levels", {})), severity=Severity(raw["severity"]),
                    enabled=raw.get("enabled", True), baseline=raw.get("baseline", False),
                    baseline_tolerance=raw.get("baseline_tolerance", DEFAULT_BASELINE_TOLERANCE),
                    decimals=raw.get("decimals", 0), label=dict(raw.get("label", {})),
                    text=dict(raw.get("text", {})))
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


def _resolved_raw_rules(chain: list[str], raw: dict[str, dict]) -> dict[str, dict]:
    merged: dict[str, dict] = {}
    for anc in reversed(chain):
        for rid, r in raw[anc].get("rules", {}).items():
            merged[rid] = deep_merge(merged.get(rid, {}), r)
    return merged


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _as_dict(v) -> dict:
    return v if isinstance(v, dict) else {}


def _clean_bounds(b) -> dict | None:
    if not isinstance(b, dict):
        return None
    out = {}
    for k in ("min", "max"):
        if k in b:
            if not _is_num(b[k]) or b[k] < 0:
                return None
            out[k] = b[k]
    if "avoid" in b:
        if not isinstance(b["avoid"], list) or not all(isinstance(x, str) for x in b["avoid"]):
            return None
        out["avoid"] = list(b["avoid"])
    if "propose" in b:
        if not isinstance(b["propose"], str):
            return None
        out["propose"] = b["propose"]
    return out


def _sanitize_overlay(where: str, ov, model: bool = False) -> dict:
    """Ne garde que les champs de calque valides ; journalise et ignore les autres."""
    if not isinstance(ov, dict):
        if ov is not None:
            _log(f"calque : entrée ignorée {where} (objet attendu)")
        return {}
    out: dict = {}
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
        if model or not isinstance(ov["levels"], dict):
            _log(f"calque : niveaux ignorés {where}")
        else:
            clean = {}
            for lv, b in ov["levels"].items():
                cb = _clean_bounds(b) if lv in LEVEL_IDS else None
                if cb is None:
                    _log(f"calque : niveau ignoré {where}/{lv}")
                else:
                    clean[lv] = cb
            if clean:
                out["levels"] = clean
    if model and "params" in ov:
        params = _as_dict(ov["params"])
        clean = {k: v for k, v in params.items() if _is_num(v) and v >= 0}
        if len(clean) != len(params) or not isinstance(ov["params"], dict):
            _log(f"calque : paramètres ignorés {where}")
        if clean:
            out["params"] = clean
    return out


def _profile_label(pid: str, raw: dict) -> dict[str, str]:
    out = dict(_as_dict(raw.get("label")))
    for code in languages.available():
        name = _as_dict(languages.raw(code).get("profiles")).get(pid)
        if isinstance(name, str) and name:
            out[code] = name
    return out


def _localize(rule: Rule, scopes: list[str]) -> None:
    """Textes de la règle dans toutes les langues livrées : pour chaque champ, le premier profil de la chaîne
    (`scopes`, du plus précis au plus général) qui le définit ; un texte écrit dans le JSON de règle sert de base."""
    for code in languages.available():
        entries = [_as_dict(_as_dict(_as_dict(languages.raw(code).get("rules")).get(s)).get(rule.id)) for s in scopes]

        def pick(field: str) -> str | None:
            return next((e[field] for e in entries if isinstance(e.get(field), str) and e[field]), None)

        label = pick("label")
        if label:
            rule.label[code] = label
        base = _as_dict(rule.text.get(code))
        title, reason = pick("title") or base.get("title"), pick("reason") or base.get("reason")
        if title and reason:
            rule.text[code] = {"title": title, "reason": reason}


_BASE_CACHE: dict[str | None, RuleSet] = {}


def load_ruleset(overlay: dict | None = None, data_dir: str | None = None, strict: bool = False) -> RuleSet:
    """Charge les règles livrées puis applique le calque utilisateur. Renvoie toujours un objet neuf.

    strict=False (exécution) : un profil à l'héritage cassé est ignoré et journalisé.
    strict=True (tests) : lève ValueError."""
    raw_profiles, raw_model = _load_raw(data_dir)
    overlay = _as_dict(overlay)
    ov_profiles = _as_dict(overlay.get("profiles"))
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
        for rid, ov in _as_dict(_as_dict(ov_profiles.get(pid)).get("rules")).items():
            if rid not in rules_raw:
                _log(f"calque : règle inconnue ignorée {pid}/{rid}")
                continue
            rules_raw[rid] = deep_merge(rules_raw[rid], _sanitize_overlay(f"{pid}/{rid}", ov))
        rules = {}
        for rid, rr in rules_raw.items():
            r = _rule_from_raw(rid, rr) or (_rule_from_raw(rid, base_raw[rid]) if rr != base_raw[rid] else None)
            if r:
                rules[rid] = r
        for r in rules.values():
            _localize(r, chain)
        profiles[pid] = Profile(id=pid, label=_profile_label(pid, d), extends=d.get("extends"),
                                match={k: list(v) for k, v in d.get("match", {}).items()},
                                rules=rules, chain=chain, own_rule_ids=set(d.get("rules", {})))

    model_raw = copy.deepcopy(raw_model)
    for rid, ov in _as_dict(overlay.get("model")).items():
        if rid not in model_raw:
            _log(f"calque : règle modèle inconnue ignorée {rid!r}")
            continue
        model_raw[rid] = deep_merge(model_raw[rid], _sanitize_overlay(f"model/{rid}", ov, model=True))
    model_rules = {}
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


def validate_overlay(overlay: dict, ruleset: RuleSet) -> dict[str, str]:
    """Codes d'erreur par cellule ("profil/règle/niveau", ".../severity", ".../levels") ; dict vide si valide.
    Les codes se traduisent par la section « validation » des fichiers de langue (i18n.validation).
    Les bornes sont contrôlées après fusion avec les valeurs de `ruleset`."""
    errors: dict[str, str] = {}
    overlay = _as_dict(overlay)
    for pid, pov in _as_dict(overlay.get("profiles")).items():
        prof = ruleset.profiles.get(pid)
        if not prof:
            continue
        for rid, rov in _as_dict(_as_dict(pov).get("rules")).items():
            rule = prof.rules.get(rid)
            if rule:
                _validate_rule_overlay(f"{pid}/{rid}", rule, _as_dict(rov), errors)
    for rid, rov in _as_dict(overlay.get("model")).items():
        rule = ruleset.model_rules.get(rid)
        if rule:
            _validate_rule_overlay(f"model/{rid}", rule, _as_dict(rov), errors, model=True)
    return errors


def _validate_rule_overlay(prefix: str, rule: Rule, rov: dict, errors: dict[str, str], model: bool = False) -> None:
    if "severity" in rov and rov["severity"] not in {s.value for s in Severity}:
        errors[f"{prefix}/severity"] = "unknown_severity"
    if "enabled" in rov and not isinstance(rov["enabled"], bool):
        errors[f"{prefix}/enabled"] = "bool_expected"
    if "levels" in rov and (model or not isinstance(rov["levels"], dict)):
        errors[f"{prefix}/levels"] = "levels_locked" if model else "levels_format"
    else:
        for lv, b in (rov.get("levels") or {}).items():
            cell = f"{prefix}/{lv}"
            if lv not in LEVEL_IDS or not isinstance(b, dict):
                errors[cell] = "unknown_level"
                continue
            merged = {**rule.levels.get(lv, {}), **b}
            lo, hi = merged.get("min"), merged.get("max")
            for v in (lo, hi):
                if v is not None and (not _is_num(v) or v < 0):
                    errors[cell] = "positive_expected"
            if cell not in errors and rule.kind == "nozzle_ratio" and any(v is not None and v > 1 for v in (lo, hi)):
                errors[cell] = "nozzle_fraction"
            if cell not in errors and lo is not None and hi is not None and lo > hi:
                errors[cell] = "min_gt_max"
    for k, v in _as_dict(rov.get("params")).items():
        if not _is_num(v) or v < 0:
            errors[f"{prefix}/params/{k}"] = "positive_expected"
