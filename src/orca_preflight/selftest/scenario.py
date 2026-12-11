"""Scénarios d'auto-test : un fichier JSON par modèle, qui reprend un tableau de test-models/RECETTE_*.md."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from ..types import JSONObject, Level, is_object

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


def _list(v: object, where: str) -> list[object]:
    if v is None:
        return []
    if not isinstance(v, list):
        raise ScenarioError(f"{where} : liste attendue")
    items: list[object] = list(v)   # pyright: ignore[reportUnknownArgumentType]
    return items


def _str_list(v: object, where: str) -> list[str]:
    items = _list(v, where)
    if not all(isinstance(x, str) for x in items):
        raise ScenarioError(f"{where} : liste de textes attendue")
    return [str(x) for x in items]


def _values(v: object, where: str) -> dict[Target, dict[str, str]]:
    if v is None:
        return {}
    if not is_object(v):
        raise ScenarioError(f"{where} : objet attendu")
    out: dict[Target, dict[str, str]] = {}
    for target, kv in v.items():
        if not _TARGET.fullmatch(target):
            raise ScenarioError(f"{where} : cible inconnue {target!r} (process, printer, filament1…9)")
        if not is_object(kv) or not all(isinstance(x, str) for x in kv.values()):
            raise ScenarioError(f"{where} : valeurs de {target!r} à donner en texte (ex. \"2\")")
        out[target] = {k: str(x) for k, x in kv.items()}
    return out


def _needs(v: object, where: str) -> dict[str, str | None]:
    """`["clé", …]` (non vide) ou `{"clé": "valeur exigée", …}`."""
    if is_object(v):
        if not all(isinstance(x, str) for x in v.values()):
            raise ScenarioError(f"{where} : valeurs exigées à donner en texte")
        return {k: str(x) for k, x in v.items()}
    return {k: None for k in _str_list(v, where)}


def _expected(v: object, where: str) -> Expected:
    if not is_object(v) or not isinstance(v.get("rule_id"), str):
        raise ScenarioError(f"{where} : constat attendu sans rule_id")
    changes = v.get("changes")
    if changes is None:
        return Expected(str(v["rule_id"]))
    if not is_object(changes):
        raise ScenarioError(f"{where} : changes doit être un objet clé → [actuelle, proposée]")
    out: dict[str, tuple[str, str]] = {}
    for k, pair in changes.items():
        p = _str_list(pair, f"{where}, changes[{k!r}]")
        if len(p) != 2:
            raise ScenarioError(f"{where} : changes[{k!r}] doit être [\"actuelle\", \"proposée\"]")
        out[k] = (p[0], p[1])
    return Expected(str(v["rule_id"]), out)


def _case(v: object, i: int) -> Case:
    if not is_object(v) or not isinstance(v.get("id"), str):
        raise ScenarioError(f"cas n° {i + 1} : id manquant")
    cid = str(v["id"])
    where = f"cas {cid}"
    try:
        level = Level(v.get("level"))
    except ValueError:
        raise ScenarioError(f"{where} : niveau inconnu {v.get('level')!r} (standard, hq, uhq)") from None
    expect: object = v.get("expect") or {}
    if not is_object(expect):
        raise ScenarioError(f"{where} : expect doit être un objet")
    present = [_expected(e, where) for e in _list(expect.get("present"), f"{where}, expect.present")]
    apply = _str_list(v.get("apply"), f"{where}, apply")
    unknown = [r for r in apply if r not in {e.rule_id for e in present}]
    if unknown:
        raise ScenarioError(f"{where} : apply cite {unknown} absents de expect.present")
    if apply and not v.get("expect_written"):
        raise ScenarioError(f"{where} : apply exige expect_written (sinon une application sans effet serait OK)")
    return Case(id=cid, level=level, set=_values(v.get("set"), f"{where}, set"), present=present,
                absent=_str_list(expect.get("absent"), f"{where}, expect.absent"), apply=apply,
                expect_written=_values(v.get("expect_written"), f"{where}, expect_written"),
                needs=_needs(v.get("needs"), f"{where}, needs"))


def load_scenario(data: JSONObject) -> Scenario:
    model = data.get("model")
    if not isinstance(model, str) or not model:
        raise ScenarioError("scénario : model manquant")
    pr: object = data.get("presets") or {}
    if not is_object(pr):
        raise ScenarioError("scénario : presets doit être un objet")
    presets = Presets(printer=pr.get("printer"), process=pr.get("process"),
                      filaments=_str_list(pr.get("filament"), "presets.filament"))
    cases = [_case(c, i) for i, c in enumerate(_list(data.get("cases"), "scénario, cases"))]
    seen: set[str] = set()
    for c in cases:
        if c.id in seen:
            raise ScenarioError(f"cas {c.id} : id en double")
        seen.add(c.id)
    return Scenario(model=model, presets=presets, cases=cases, manual=_str_list(data.get("manual"), "manual"),
                    ignore=_str_list(data.get("ignore"), "ignore"))


def scenario_from_file(path: Path) -> Scenario:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not is_object(data):
        raise ScenarioError(f"{path.name} : objet JSON attendu")
    try:
        return load_scenario(data)
    except ScenarioError as exc:
        raise ScenarioError(f"{path.name} : {exc}") from None
