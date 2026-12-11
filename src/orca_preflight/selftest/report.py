"""Rapport d'auto-test lisible et code de sortie du lanceur."""
from __future__ import annotations

from .texts import tr
from .verdict import Outcome, Status


def label(status: Status) -> str:
    return tr(f"status_{status.name}")


def render(outcomes: list[Outcome], manual: list[str], title: str) -> str:
    n = {s: sum(o.status is s for o in outcomes) for s in Status}
    head = tr("report_head", title=title, n=len(outcomes), ok=n[Status.OK], fail=n[Status.FAIL],
              check=n[Status.CHECK])
    if manual:
        head += tr("report_manual_count", n=len(manual))
    lines = [head]
    for status in (Status.FAIL, Status.CHECK):
        bad = [o for o in outcomes if o.status is status]
        if bad:
            lines += ["", f"## {label(status)}"]
            lines += [tr("report_item", cid=o.case_id, model=o.model, msgs=" ; ".join(o.messages)) for o in bad]
    if manual:
        lines += ["", f"## {tr('report_manual')}"] + [f"- {m}" for m in manual]
    return "\n".join(lines) + "\n"


def exit_code(outcomes: list[Outcome], manual: list[str]) -> int:
    if any(o.status is Status.FAIL for o in outcomes):
        return 1
    if manual or any(o.status is Status.CHECK for o in outcomes):
        return 2
    return 0
