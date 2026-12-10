"""Rapport d'auto-test lisible et code de sortie du lanceur."""
from __future__ import annotations

from .verdict import Outcome, Status


def render(outcomes: list[Outcome], manual: list[str], title: str) -> str:
    n = {s: sum(o.status is s for o in outcomes) for s in Status}
    head = (f"{title} — {len(outcomes)} cas : {n[Status.OK]} OK, {n[Status.FAIL]} ÉCHEC, "
            f"{n[Status.CHECK]} À VÉRIFIER")
    if manual:
        head += f" (+ {len(manual)} manuel)"
    lines = [head]
    for status in (Status.FAIL, Status.CHECK):
        bad = [o for o in outcomes if o.status is status]
        if bad:
            lines += ["", f"## {status.value}"]
            lines += [f"- {o.case_id} ({o.model}) : {' ; '.join(o.messages)}" for o in bad]
    if manual:
        lines += ["", "## Manuel"] + [f"- {m}" for m in manual]
    return "\n".join(lines) + "\n"


def exit_code(outcomes: list[Outcome], manual: list[str]) -> int:
    if any(o.status is Status.FAIL for o in outcomes):
        return 1
    if manual or any(o.status is Status.CHECK for o in outcomes):
        return 2
    return 0
