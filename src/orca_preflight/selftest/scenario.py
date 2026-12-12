"""Scénarios d'auto-test : un fichier JSON par modèle, qui reprend un tableau de test-models/RECETTE_*.md."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..types import JSONObject, Level, is_object
from .texts import lang, tr

type Target = str   # "process", "printer" ou "filament1" … "filament9"
_TARGET = re.compile(r"process|printer|filament[1-9]")


class ScenarioError(ValueError):
    pass


@dataclass(frozen=True)
class Expected:
    rule_id: str
    changes: dict[str, tuple[str, str]] | None = None   # clé → (valeur actuelle, proposée)


@dataclass(frozen=True)
class Case:
    id: str
    level: Level
    set: dict[Target, dict[str, str]] = field(default_factory=lambda: {})
    present: list[Expected] = field(default_factory=lambda: [])
    absent: list[str] = field(default_factory=lambda: [])
    apply: list[str] = field(default_factory=lambda: [])
    expect_written: dict[Target, dict[str, str]] = field(default_factory=lambda: {})
    # préconditions : clé → valeur exigée (None : non vide). Non tenue → À VÉRIFIER, jamais ÉCHEC
    needs: dict[str, str | None] = field(default_factory=lambda: {})


@dataclass(frozen=True)
class Presets:
    printer: str | None = None
    process: str | None = None
    filaments: list[str] = field(default_factory=lambda: [])


@dataclass(frozen=True)
class Scenario:
    model: str
    presets: Presets
    cases: list[Case]
    manual: list[str]
    ignore: list[str] = field(default_factory=lambda: [])   # constats sans rapport avec les cas : non jugés
    overlay: JSONObject | None = None   # calque utilisateur (règles perso…) posé avant les cas


def _list(v: object, where: str) -> list[object]:
    if v is None:
        return []
    if not isinstance(v, list):
        raise ScenarioError(tr("sc_list", where=where))
    items: list[object] = list(v)   # pyright: ignore[reportUnknownArgumentType]
    return items


def _str_list(v: object, where: str) -> list[str]:
    items = _list(v, where)
    if not all(isinstance(x, str) for x in items):
        raise ScenarioError(tr("sc_str_list", where=where))
    return [str(x) for x in items]


def _texts(v: object, where: str) -> list[str]:
    """Textes libres (vérifications manuelles) : `"texte"` ou `{"fr": "…", "en": "…"}`, pris dans la langue
    du rapport, sinon dans l'autre."""
    out: list[str] = []
    for x in _list(v, where):
        if isinstance(x, str):
            out.append(x)
        elif is_object(x) and all(isinstance(t, str) for t in x.values()) and (x.get("fr") or x.get("en")):
            out.append(str(x.get(lang()) or x.get("fr") or x.get("en")))
        else:
            raise ScenarioError(tr("sc_texts", where=where))
    return out


def _values(v: object, where: str) -> dict[Target, dict[str, str]]:
    if v is None:
        return {}
    if not is_object(v):
        raise ScenarioError(tr("sc_object", where=where))
    out: dict[Target, dict[str, str]] = {}
    for target, kv in v.items():
        if not _TARGET.fullmatch(target):
            raise ScenarioError(tr("sc_target", where=where, target=repr(target)))
        if not is_object(kv) or not all(isinstance(x, str) for x in kv.values()):
            raise ScenarioError(tr("sc_values_text", where=where, target=repr(target)))
        out[target] = {k: str(x) for k, x in kv.items()}
    return out


def _needs(v: object, where: str) -> dict[str, str | None]:
    """`["clé", …]` (non vide) ou `{"clé": "valeur exigée", …}`."""
    if is_object(v):
        if not all(isinstance(x, str) for x in v.values()):
            raise ScenarioError(tr("sc_needs_text", where=where))
        return {k: str(x) for k, x in v.items()}
    return {k: None for k in _str_list(v, where)}


def _expected(v: object, where: str) -> Expected:
    if not is_object(v) or not isinstance(v.get("rule_id"), str):
        raise ScenarioError(tr("sc_rule_id", where=where))
    changes = v.get("changes")
    if changes is None:
        return Expected(str(v["rule_id"]))
    if not is_object(changes):
        raise ScenarioError(tr("sc_changes", where=where))
    out: dict[str, tuple[str, str]] = {}
    for k, pair in changes.items():
        p = _str_list(pair, f"{where}, changes[{k!r}]")
        if len(p) != 2:
            raise ScenarioError(tr("sc_pair", where=where, key=repr(k)))
        out[k] = (p[0], p[1])
    return Expected(str(v["rule_id"]), out)


def _case(v: object, i: int) -> Case:
    if not is_object(v) or not isinstance(v.get("id"), str):
        raise ScenarioError(tr("sc_no_id", n=i + 1))
    cid = str(v["id"])
    where = tr("sc_case", cid=cid)
    try:
        level = Level(v.get("level"))
    except ValueError:
        raise ScenarioError(tr("sc_level", where=where, level=repr(v.get("level")))) from None
    expect: object = v.get("expect") or {}
    if not is_object(expect):
        raise ScenarioError(tr("sc_expect", where=where))
    present = [_expected(e, where) for e in _list(expect.get("present"), f"{where}, expect.present")]
    apply = _str_list(v.get("apply"), f"{where}, apply")
    unknown = [r for r in apply if r not in {e.rule_id for e in present}]
    if unknown:
        raise ScenarioError(tr("sc_apply_unknown", where=where, rules=unknown))
    if apply and not v.get("expect_written"):
        raise ScenarioError(tr("sc_apply_written", where=where))
    return Case(id=cid, level=level, set=_values(v.get("set"), f"{where}, set"), present=present,
                absent=_str_list(expect.get("absent"), f"{where}, expect.absent"), apply=apply,
                expect_written=_values(v.get("expect_written"), f"{where}, expect_written"),
                needs=_needs(v.get("needs"), f"{where}, needs"))


def load_scenario(data: JSONObject) -> Scenario:
    model = data.get("model")
    if not isinstance(model, str) or not model:
        raise ScenarioError(tr("sc_model"))
    pr: object = data.get("presets") or {}
    if not is_object(pr):
        raise ScenarioError(tr("sc_presets"))
    presets = Presets(printer=pr.get("printer"), process=pr.get("process"),
                      filaments=_str_list(pr.get("filament"), "presets.filament"))
    cases = [_case(c, i) for i, c in enumerate(_list(data.get("cases"), tr("sc_cases")))]
    seen: set[str] = set()
    for c in cases:
        if c.id in seen:
            raise ScenarioError(tr("sc_dup", where=tr("sc_case", cid=c.id)))
        seen.add(c.id)
    overlay = data.get("overlay")
    if overlay is not None and not is_object(overlay):
        raise ScenarioError(tr("sc_object", where="overlay"))
    return Scenario(model=model, presets=presets, cases=cases, manual=_texts(data.get("manual"), "manual"),
                    ignore=_str_list(data.get("ignore"), "ignore"), overlay=overlay)


def scenario_from_file(path: Path) -> Scenario:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not is_object(data):
        raise ScenarioError(tr("sc_json", file=path.name))
    try:
        return load_scenario(data)
    except ScenarioError as exc:
        raise ScenarioError(tr("sc_in_file", file=path.name, exc=exc)) from None
