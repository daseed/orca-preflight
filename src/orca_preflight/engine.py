"""Orchestration d'une analyse : couches 3 → 2 → 1, déduplication des corrections, tri."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import TypedDict

from . import i18n
from .checks.baseline import check_baseline
from .checks.model_rules import check_model
from .checks.settings import check_settings
from .profiles import select_profile
from .rules.loader import RuleSet
from .types import Finding, Level, Snapshot, Target


class SlotHeader(TypedDict):
    slot: int
    name: str
    profile_id: str
    profile_label: str


class Header(TypedDict):
    """En-tête d'une analyse, envoyé tel quel à la page."""
    process: str
    slots: list[SlotHeader]


@dataclass
class Analysis:
    id: str
    level: Level
    fingerprint: str
    header: Header
    findings: list[Finding]


def _flagged_key(f: Finding) -> tuple[Target, int | None, str] | None:
    if not f.key:
        return None
    _, target, slot, _ = f.id.split("|", 3)
    return Target(target), (int(slot) if slot else None), f.key


def analyze(snap: Snapshot, ruleset: RuleSet, level: Level, lang: str) -> Analysis:
    model = check_model(snap, ruleset, level, lang)
    settings = check_settings(snap, ruleset, level, lang)
    already = {k for k in map(_flagged_key, settings) if k}
    baseline = check_baseline(snap, ruleset, level, lang, already=already)

    layered = model + settings + baseline            # ordre de spécificité à gravité égale
    order = sorted(range(len(layered)), key=lambda i: (layered[i].severity.rank, i))
    claimed: dict[tuple[Target, int | None, str], str] = {}
    for i in order:
        f = layered[i]
        if not f.corrections:
            continue
        keys = [(c.target, c.slot, c.key) for c in f.corrections]
        owner = next((claimed[k] for k in keys if k in claimed), None)
        if owner is not None:
            f.corrections = []
            f.note = i18n.t(lang, "same_fix_as", title=owner)
        else:
            for k in keys:
                claimed[k] = f.title

    findings = sorted(layered, key=lambda f: (f.severity.rank, f.title))
    header: Header = {"process": snap.process_name,
                      "slots": [{"slot": fs.slot, "name": fs.name, "profile_id": p.id,
                                 "profile_label": p.label.get(lang) or p.label.get("en") or p.id}
                                for fs, p in ((fs, select_profile(fs, ruleset)) for fs in snap.filaments)]}

    return Analysis(id=uuid.uuid4().hex, level=level, fingerprint=snap.fingerprint, header=header, findings=findings)
