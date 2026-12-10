"""Application des corrections via les transactions de presets d'Orca.

À appeler HORS du thread UI : `filament.begin_update` y est refusé par Orca.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from . import i18n
from .types import Correction, Target

if TYPE_CHECKING:
    from .orca_api import OrcaModule, PresetTransaction


@dataclass
class ApplyReport:
    applied: list[Correction] = field(default_factory=list[Correction])
    failed: list[tuple[Correction, str]] = field(default_factory=list[tuple[Correction, str]])
    shared_warnings: list[str] = field(default_factory=list[str])
    deferred: list[Correction] = field(default_factory=list[Correction])   # autres slots filament : au prochain passage
    save_first: str | None = None   # preset filament à enregistrer avant de corriger un autre filament


def _run(begin: Callable[[], PresetTransaction], group: list[Correction], report: ApplyReport, lang: str) -> None:
    try:
        tx = begin()
        for c in group:
            tx.set(c.key, c.value)
        res = tx.commit()
    except Exception as exc:  # ValueError, RuntimeError, IndexError… : la transaction est perdue, pas les suivantes
        report.failed.extend((c, str(exc) or type(exc).__name__) for c in group)
        return
    report.applied.extend(group)
    shared = list(res.shared_slots)
    if len(shared) > 1:
        report.shared_warnings.append(i18n.t(lang, "shared_preset", name=res.target_name,
                                             slots=", ".join(map(str, shared))))


def apply_corrections(orca_mod: OrcaModule, corrections: list[Correction], lang: str = "en",
                      dirty_filament: str | None = None, slot_names: list[str] | None = None) -> ApplyReport:
    """`dirty_filament` : preset filament en cours d'édition avec des modifications non enregistrées ; `slot_names` :
    nom du preset de chaque slot. Les deux se lisent sur le thread UI, avant l'appel."""
    report = ApplyReport()
    seen: set[tuple[Target, int | None, str]] = set()
    process: list[Correction] = []
    by_slot: dict[int, list[Correction]] = {}
    for c in corrections:
        target: object = c.target   # une correction mal formée peut porter n'importe quoi
        if target is Target.PROCESS:
            slot = None
        elif target is Target.FILAMENT and c.slot is not None:
            slot = c.slot
        else:
            report.failed.append((c, f"unsupported target {getattr(target, 'value', target)!r}"))
            continue
        k = (c.target, slot, c.key)
        if k in seen:
            continue
        seen.add(k)
        (process if slot is None else by_slot.setdefault(slot, [])).append(c)

    editor = orca_mod.host.preset
    if process:
        _run(lambda: editor.process.begin_update(), process, report, lang)
    slots = sorted(by_slot)
    first = slots[0] if slots else None
    if first is not None and dirty_filament and slot_names and 0 < first <= len(slot_names) \
            and slot_names[first - 1] != dirty_filament:
        # sinon Orca ouvre « Transférer / Abandonner / Enregistrer » ; « Transférer » perdrait la correction précédente
        report.save_first = dirty_filament
        report.deferred.extend(c for sl in slots for c in by_slot[sl])
        return report
    if first is not None:   # un seul slot filament par passage, les autres attendent le suivant
        _run(lambda: editor.filament.begin_update(slot_number=first), by_slot[first], report, lang)
        report.deferred.extend(c for sl in slots[1:] for c in by_slot[sl])
    return report
