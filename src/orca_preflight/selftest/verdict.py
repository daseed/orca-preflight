"""Jugement d'un cas : OK, ÉCHEC, ou À VÉRIFIER dès qu'un doute subsiste (jamais un faux OK)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from ..engine import Analysis
from ..types import JSONObject, is_object
from .scenario import Case, Target


class Status(Enum):
    OK = "OK"
    FAIL = "ÉCHEC"
    CHECK = "À VÉRIFIER"


_RANK = {Status.OK: 0, Status.CHECK: 1, Status.FAIL: 2}


@dataclass
class Outcome:
    case_id: str
    model: str
    status: Status
    messages: list[str] = field(default_factory=lambda: [])


def _same_number(a: str | None, b: str | None) -> bool:
    try:
        return a is not None and b is not None and float(a) == float(b)
    except ValueError:
        return False


class _Acc:
    def __init__(self, case: Case, model: str) -> None:
        self.out = Outcome(case.id, model, Status.OK)

    def add(self, status: Status, msg: str) -> None:
        if _RANK[status] > _RANK[self.out.status]:
            self.out.status = status
        self.out.messages.append(msg)

    def compare(self, what: str, expected: str, got: str | None) -> None:
        if got == expected:
            return
        if _same_number(expected, got):
            self.add(Status.CHECK, f"{what} : {got!r} au lieu de {expected!r} (même nombre, forme différente)")
        else:
            self.add(Status.FAIL, f"{what} : {got!r} au lieu de {expected!r}")


def judge_findings(case: Case, model: str, analysis: Analysis, ignore: list[str] | None = None) -> Outcome:
    acc = _Acc(case, model)
    by_rule = {f.rule_id: f for f in analysis.findings}
    for e in case.present:
        f = by_rule.get(e.rule_id)
        if f is None:
            acc.add(Status.FAIL, f"constat « {e.rule_id} » absent")
            continue
        changes = {c.key: c for c in f.changes}
        for key, (cur, prop) in (e.changes or {}).items():
            c = changes.get(key)
            if c is None:
                acc.add(Status.FAIL, f"« {e.rule_id} » ne propose pas de changer {key}")
                continue
            acc.compare(f"« {e.rule_id} », {key} actuel", cur, c.current)
            acc.compare(f"« {e.rule_id} », {key} proposé", prop, c.proposed)
    for rid in case.absent:
        if rid in by_rule:
            acc.add(Status.FAIL, f"constat « {rid} » présent alors qu'il ne devrait pas")
    known = {e.rule_id for e in case.present} | set(case.absent) | set(ignore or [])
    extra = sorted({f.rule_id for f in analysis.findings} - known)
    if extra:
        acc.add(Status.CHECK, f"constats en plus, non prévus par le scénario : {', '.join(extra)}")
    return acc.out


def _items(v: object) -> list[object]:
    if not isinstance(v, list):
        return []
    items: list[object] = list(v)   # pyright: ignore[reportUnknownArgumentType]
    return items


def judge_apply(case: Case, model: str, apply_result: JSONObject,
                written: dict[Target, dict[str, str | None]]) -> Outcome:
    acc = _Acc(case, model)
    for f in _items(apply_result.get("failed")):
        text = f.get("text") or f.get("key") if is_object(f) else f
        acc.add(Status.FAIL, f"application refusée : {text}")
    for w in _items(apply_result.get("warnings")):
        acc.add(Status.CHECK, f"avertissement à l'application : {w}")
    for target, kv in case.expect_written.items():
        for key, val in kv.items():
            acc.compare(f"valeur écrite {target}.{key}", val, written.get(target, {}).get(key))
    return acc.out


def merge(a: Outcome, b: Outcome) -> Outcome:
    status = a.status if _RANK[a.status] >= _RANK[b.status] else b.status
    return Outcome(a.case_id, a.model, status, a.messages + b.messages)


def check(case_id: str, model: str, why: str, how: str) -> Outcome:
    return Outcome(case_id, model, Status.CHECK, [f"{why} — dans Orca : {how}"])
