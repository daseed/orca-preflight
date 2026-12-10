"""Application des corrections via les transactions de presets d'Orca.

À appeler HORS du thread UI : `filament.begin_update` y est refusé par Orca.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import i18n
from .types import Correction, Target


@dataclass
class ApplyReport:
    applied: list[Correction] = field(default_factory=list)
    failed: list[tuple[Correction, str]] = field(default_factory=list)
    shared_warnings: list[str] = field(default_factory=list)
    deferred: list[Correction] = field(default_factory=list)   # autres slots filament : au prochain passage
    save_first: str | None = None   # preset filament à enregistrer avant de corriger un autre filament


def _run(begin, group: list[Correction], report: ApplyReport, lang: str) -> None:
    try:
        tx = begin()
        for c in group:
            tx.set(c.key, c.value)
        res = tx.commit()
    except Exception as exc:  # ValueError, RuntimeError, IndexError… : la transaction est perdue, pas les suivantes
        report.failed.extend((c, str(exc) or type(exc).__name__) for c in group)
        return
    report.applied.extend(group)
    shared = list(getattr(res, "shared_slots", None) or [])
    if len(shared) > 1:
        report.shared_warnings.append(i18n.t(lang, "shared_preset", name=res.target_name,
                                             slots=", ".join(map(str, shared))))


def apply_corrections(orca_mod, corrections: list[Correction], lang: str = "en", dirty_filament: str | None = None,
                      slot_names: list[str] | None = None) -> ApplyReport:
    """`dirty_filament` : preset filament en cours d'édition avec des modifications non enregistrées ; `slot_names` :
    nom du preset de chaque slot. Les deux se lisent sur le thread UI, avant l'appel."""
    report = ApplyReport()
    seen: set[tuple] = set()
    process: list[Correction] = []
    by_slot: dict[int, list[Correction]] = {}
    for c in corrections:
        if c.target not in (Target.PROCESS, Target.FILAMENT) or (c.target is Target.FILAMENT and c.slot is None):
            report.failed.append((c, f"unsupported target {getattr(c.target, 'value', c.target)!r}"))
            continue
        k = (c.target, c.slot, c.key)
        if k in seen:
            continue
        seen.add(k)
        (process if c.target is Target.PROCESS else by_slot.setdefault(c.slot, [])).append(c)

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
    for i, slot in enumerate(slots):
        if i == 0:
            _run(lambda s=slot: editor.filament.begin_update(slot_number=s), by_slot[slot], report, lang)
        else:
            report.deferred.extend(by_slot[slot])
    return report
